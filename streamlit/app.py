import os
from io import BytesIO

import requests
import streamlit as st
from PIL import Image

API_URL = os.getenv("FISHFRESH_API_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = 20

st.set_page_config(
    page_title="FishFresh | Batch & Image Console",
    page_icon="🐟",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
  .stApp { background: #f3f7f5; }
  [data-testid="stHeader"] { background: rgba(243,247,245,.92); }
  .hero { background: linear-gradient(120deg,#103d40,#176b65); padding: 28px 30px;
          border-radius: 18px; color: white; margin-bottom: 18px; }
  .hero h1 { color: white; margin: 0; font-size: 2rem; }
  .hero p { color: #c7e8df; margin: 7px 0 0; }
  .panel { background: white; border: 1px solid #e0ebe6; padding: 18px;
           border-radius: 14px; margin-bottom: 14px; }
  .small-note { color: #6b817a; font-size: .88rem; }
  div.stButton > button, div.stFormSubmitButton > button {
      border-radius: 9px; font-weight: 650; min-height: 42px;
  }
</style>
""", unsafe_allow_html=True)

def api_request(method, path, **kwargs):
    try:
        response = requests.request(method, f"{API_URL}{path}", timeout=TIMEOUT, **kwargs)
        if response.ok:
            return response, None
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        return response, f"API {response.status_code}: {detail}"
    except requests.RequestException as exc:
        return None, f"Cannot reach the API: {exc}"

st.markdown(
    '<div class="hero"><h1>🐟 FishFresh Console</h1>'
    '<p>Image-quality checks · Fish batch registration · QR traceability</p></div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.title("Workspace")
    st.caption("Developer and operator console")
    st.text_input("Backend API URL", value=API_URL, key="api_url_input")
    if st.button("Check backend", use_container_width=True):
        response, error = api_request("GET", "/health")
        if error:
            st.error(error)
        else:
            st.success("Backend and database are online.")
            st.json(response.json())
    st.divider()
    st.caption("Current endpoint")
    st.code(st.session_state.get("api_url_input", API_URL), language="text")
    st.caption("Set FISHFRESH_API_URL before starting Streamlit to change the default endpoint.")

API_URL = st.session_state.get("api_url_input", API_URL).rstrip("/")
health_response, health_error = api_request("GET", "/health")
if health_error:
    st.error(f"Backend status: offline — {health_error}")
else:
    health = health_response.json()
    st.success(f"Backend connected · Database: {health.get('database', 'unknown')}")

image_tab, register_tab, lookup_tab = st.tabs(
    ["📷 Image quality", "＋ Register batch", "⌕ Find batch"]
)

with image_tab:
    st.subheader("Fish photo quality check")
    st.write("Upload a photo to check resolution, blur and lighting before storing or reviewing it.")
    photo = st.file_uploader("Choose a fish photo", type=["jpg", "jpeg", "png", "webp"])
    if photo:
        col_photo, col_result = st.columns([1, 1], gap="large")
        with col_photo:
            st.image(photo, caption=photo.name, use_container_width=True)
        with col_result:
            if st.button("Run image-quality check", type="primary", use_container_width=True):
                response, error = api_request(
                    "POST",
                    "/api/scan/image",
                    files={"image": (photo.name, photo.getvalue(), photo.type or "image/jpeg")},
                )
                if error:
                    st.error(error)
                else:
                    result = response.json()
                    if result["image_quality"] == "usable":
                        st.success("Image quality checks passed")
                    else:
                        st.warning("Retake recommended")
                    m1, m2 = st.columns(2)
                    m1.metric("Resolution", f'{result["width"]} × {result["height"]}')
                    m2.metric("Sharpness score", result["sharpness_score"])
                    st.write(f'Brightness: **{result["mean_brightness"]}**')
                    for issue in result.get("issues", []):
                        st.warning(issue)
                    st.info(result["message"])
                    st.error(result["disclaimer"])
                    st.caption(f'Model status: {result["model_status"]}')
                    if result.get("visual_assessment"):
                        assessment = result["visual_assessment"]
                        st.subheader(f'Experimental visual estimate: {assessment["label"].replace("_", " ")}')
                        st.metric("Top class confidence", f'{assessment["confidence"] * 100:.1f}%')
                        st.json(assessment["class_probabilities"])
                        st.warning(assessment["interpretation"])
                    else:
                        st.info("No visual model estimate was produced. Install a trained model to enable experimental visual estimates.")

with register_tab:
    st.subheader("Register a new fish batch")
    st.write("Required fields are species and supplier. The API generates a unique QR token.")
    with st.form("register_batch", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            species = st.text_input("Fish species *", placeholder="Indian mackerel")
            supplier = st.text_input("Supplier name *", placeholder="Supplier or landing centre")
        with c2:
            landing_date = st.text_input("Landing date (YYYY-MM-DD)", placeholder="2026-12-30")
            source_location = st.text_input("Source location", placeholder="Harbour / town")
        notes = st.text_area("Notes", placeholder="Optional batch notes")
        submitted = st.form_submit_button("Register batch and create QR", type="primary")
    if submitted:
        if len(species.strip()) < 2 or len(supplier.strip()) < 2:
            st.error("Enter a species and supplier name (at least two characters each).")
        else:
            payload = {
                "species": species.strip(),
                "supplier": supplier.strip(),
                "landing_date": landing_date.strip() or None,
                "source_location": source_location.strip() or None,
                "notes": notes.strip() or None,
            }
            response, error = api_request("POST", "/api/batches", json=payload)
            if error:
                st.error(error)
            else:
                created = response.json()
                st.session_state["created_batch_token"] = created["token"]
                st.success("Batch registered successfully.")
                st.code(created["token"], language="text")
                qr_response, qr_error = api_request("GET", created["qr_path"])
                if qr_error:
                    st.error(qr_error)
                else:
                    st.image(Image.open(BytesIO(qr_response.content)), caption="Batch QR code", width=240)
                    st.download_button(
                        "Download batch QR",
                        data=qr_response.content,
                        file_name=f"fishfresh-{created['token'][:10]}.png",
                        mime="image/png",
                    )
                st.caption("Keep the QR code attached to the correct physical batch. The code does not independently verify the fish.")

with lookup_tab:
    st.subheader("Retrieve a batch record")
    token_default = st.session_state.get("created_batch_token", "")
    token = st.text_input("Batch token", value=token_default, key="lookup_token")
    if st.button("Find batch record", type="primary", disabled=not token.strip()):
        response, error = api_request("GET", f"/api/batches/{token.strip()}")
        if error:
            st.error(error)
        else:
            record = response.json()
            st.success("Batch record found")
            st.dataframe(
                [{"Field": key.replace("_", " ").title(), "Value": value or "—"}
                 for key, value in record.items()],
                hide_index=True,
                use_container_width=True,
            )
            qr_response, qr_error = api_request("GET", f"/api/batches/{token.strip()}/qr")
            if not qr_error:
                st.image(Image.open(BytesIO(qr_response.content)), caption="Batch QR", width=200)

st.divider()
st.caption(
    "FishFresh prototype. Image quality is not a freshness or food-safety test. "
    "A QR lookup retrieves stored details but does not prove the physical batch matches the record."
)
