import os
from io import BytesIO

import requests
from PIL import Image
import streamlit as st

API_URL = os.getenv("FISHFRESH_API_URL", "http://127.0.0.1:8000")

st.set_page_config(page_title="FishFresh Test Console", page_icon="🐟", layout="centered")
st.title("🐟 FishFresh — Developer Test Console")
st.caption("Prototype for image-quality checks and QR traceability.")

with st.expander("1. Test the fish image upload"):
    photo = st.file_uploader("Choose a fish image", type=["jpg", "jpeg", "png", "webp"])
    if photo and st.button("Check image quality"):
        try:
            response = requests.post(
                f"{API_URL}/api/scan/image",
                files={"image": (photo.name, photo.getvalue(), photo.type)},
                timeout=30,
            )
            if response.ok:
                data = response.json()
                st.json(data)
                st.warning("This is only an image-quality check. It is NOT a freshness or food-safety result.")
            else:
                st.error(f"API error {response.status_code}: {response.text}")
        except requests.RequestException as exc:
            st.error(f"Could not reach the API: {exc}")

st.divider()
st.subheader("2. Register a fish batch")
with st.form("batch_form"):
    species = st.text_input("Fish species", placeholder="Example: Indian mackerel")
    supplier = st.text_input("Supplier name")
    landing_date = st.text_input("Landing date (optional)", placeholder="YYYY-MM-DD")
    source_location = st.text_input("Source location (optional)")
    notes = st.text_area("Notes (optional)")
    submitted = st.form_submit_button("Register batch")
if submitted:
    if not species.strip() or not supplier.strip():
        st.error("Species and supplier are required.")
    else:
        try:
            response = requests.post(
                f"{API_URL}/api/batches",
                json={
                    "species": species,
                    "supplier": supplier,
                    "landing_date": landing_date or None,
                    "source_location": source_location or None,
                    "notes": notes or None,
                },
                timeout=15,
            )
            if response.ok:
                result = response.json()
                st.success("Batch registered.")
                st.code(result["token"])
                qr_response = requests.get(f"{API_URL}/api/batches/{result['token']}/qr", timeout=15)
                if qr_response.ok:
                    st.image(Image.open(BytesIO(qr_response.content)), caption="Batch QR code", width=220)
                st.info("Scan this QR code in the FishFresh mobile app to retrieve the saved batch record.")
            else:
                st.error(response.text)
        except requests.RequestException as exc:
            st.error(f"Could not reach the API: {exc}")

st.divider()
st.subheader("3. Look up a batch")
token = st.text_input("Batch token")
if st.button("Find batch"):
    if not token.strip():
        st.error("Enter a batch token.")
    else:
        try:
            response = requests.get(f"{API_URL}/api/batches/{token.strip()}", timeout=15)
            if response.ok:
                st.json(response.json())
            elif response.status_code == 404:
                st.warning("No batch found for this token.")
            else:
                st.error(response.text)
        except requests.RequestException as exc:
            st.error(f"Could not reach the API: {exc}")

st.caption(f"API endpoint: {API_URL}")
