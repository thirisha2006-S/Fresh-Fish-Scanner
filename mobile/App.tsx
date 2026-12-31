import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator, Alert, Image, SafeAreaView, ScrollView, StatusBar,
  StyleSheet, Text, TextInput, TouchableOpacity, View
} from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import * as ImagePicker from "expo-image-picker";

const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? "").trim().replace(/\/$/, "");
type Tab = "scan" | "trace" | "about";
type Batch = {
  token: string; species: string; supplier: string; landing_date?: string | null;
  source_location?: string | null; notes?: string | null; created_at?: string;
};
type ScanResult = {
  image_quality: string; width: number; height: number; sharpness_score: number;
  mean_brightness: number; issues: string[]; model_status: string;
  visual_assessment: null | { label: string; top_class: string; confidence: number; class_probabilities: Record<string, number>; interpretation: string };
  freshness_prediction: null | { label: string; confidence: number; probabilities: Record<string, number> };
  message: string; disclaimer: string;
};

async function responseData(response: Response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "The request could not be completed.";
    throw new Error(detail);
  }
  return data;
}
function Field({ label, value, onChangeText, multiline = false, keyboardType }: any) {
  return (
    <View style={styles.fieldWrap}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <TextInput
        value={value} onChangeText={onChangeText} multiline={multiline}
        keyboardType={keyboardType} placeholderTextColor="#789097"
        style={[styles.input, multiline && styles.multiline]}
        autoCapitalize="sentences"
      />
    </View>
  );
}
function Action({ title, onPress, secondary = false, disabled = false }: any) {
  return (
    <TouchableOpacity activeOpacity={0.82} disabled={disabled} onPress={onPress}
      style={[styles.action, secondary && styles.secondaryAction, disabled && styles.disabled]}>
      <Text style={[styles.actionText, secondary && styles.secondaryText]}>{title}</Text>
    </TouchableOpacity>
  );
}
function SectionTitle({ eyebrow, title, detail }: any) {
  return <View style={styles.sectionTitle}>
    <Text style={styles.eyebrow}>{eyebrow}</Text>
    <Text style={styles.sectionHeading}>{title}</Text>
    {!!detail && <Text style={styles.muted}>{detail}</Text>}
  </View>;
}

export default function App() {
  const [tab, setTab] = useState<Tab>("scan");
  const [permission, requestPermission] = useCameraPermissions();
  const [photo, setPhoto] = useState<ImagePicker.ImagePickerAsset | null>(null);
  const [scanResult, setScanResult] = useState<ScanResult | null>(null);
  const [batch, setBatch] = useState<Batch | null>(null);
  const [token, setToken] = useState("");
  const [qrUri, setQrUri] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cameraMode, setCameraMode] = useState(false);
  const [apiStatus, setApiStatus] = useState<"checking" | "online" | "offline" | "unset">("checking");
  const scanHandled = useRef(false);

  const [species, setSpecies] = useState("");
  const [supplier, setSupplier] = useState("");
  const [landingDate, setLandingDate] = useState("");
  const [sourceLocation, setSourceLocation] = useState("");
  const [notes, setNotes] = useState("");

  useEffect(() => {
    let active = true;
    async function checkApi() {
      if (!API_URL) { if (active) setApiStatus("unset"); return; }
      try {
        const response = await fetch(`${API_URL}/health`);
        if (active) setApiStatus(response.ok ? "online" : "offline");
      } catch { if (active) setApiStatus("offline"); }
    }
    void checkApi();
    return () => { active = false; };
  }, []);

  function requireApi() {
    if (!API_URL) {
      Alert.alert("Backend URL missing", "Create mobile/.env and set EXPO_PUBLIC_API_URL to your running backend URL, then restart Expo or rebuild the APK.");
      return false;
    }
    return true;
  }

  async function choosePhoto(useCamera: boolean) {
    try {
      if (useCamera) {
        const permissionResult = await ImagePicker.requestCameraPermissionsAsync();
        if (!permissionResult.granted) {
          Alert.alert("Camera permission needed", "Allow camera access in your phone settings to take a fish photo.");
          return;
        }
      } else {
        const permissionResult = await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!permissionResult.granted) {
          Alert.alert("Photo permission needed", "Allow photo-library access to select a fish photo.");
          return;
        }
      }
      const picked = useCamera
        ? await ImagePicker.launchCameraAsync({ mediaTypes: ["images"], quality: 0.85 })
        : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.85 });
      if (!picked.canceled && picked.assets[0]) {
        setPhoto(picked.assets[0]);
        setScanResult(null);
      }
    } catch (error) {
      Alert.alert("Photo unavailable", String(error));
    }
  }

  async function checkPhoto() {
    if (!photo || busy || !requireApi()) return;
    setBusy(true);
    setScanResult(null);
    try {
      const form = new FormData();
      form.append("image", {
        uri: photo.uri, name: photo.fileName ?? "fish-photo.jpg",
        type: photo.mimeType ?? "image/jpeg"
      } as any);
      const response = await fetch(`${API_URL}/api/scan/image`, { method: "POST", body: form });
      setScanResult(await responseData(response));
    } catch (error) {
      Alert.alert("Image check failed", `${String(error)}\n\nCheck your backend URL and network connection.`);
    } finally { setBusy(false); }
  }

  async function registerBatch() {
    if (busy || !requireApi()) return;
    if (species.trim().length < 2 || supplier.trim().length < 2) {
      Alert.alert("Required details", "Enter a species and supplier name (at least two characters each).");
      return;
    }
    setBusy(true); setBatch(null); setQrUri(null);
    try {
      const response = await fetch(`${API_URL}/api/batches`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          species: species.trim(), supplier: supplier.trim(),
          landing_date: landingDate.trim() || null,
          source_location: sourceLocation.trim() || null, notes: notes.trim() || null
        })
      });
      const created = await responseData(response);
      const record = await responseData(await fetch(`${API_URL}/api/batches/${encodeURIComponent(created.token)}`));
      setBatch(record); setToken(created.token); setQrUri(`${API_URL}${created.qr_path}`);
    } catch (error) {
      Alert.alert("Could not register batch", String(error));
    } finally { setBusy(false); }
  }

  async function lookupBatch(value = token) {
    const clean = value.trim();
    if (!clean || busy || !requireApi()) return;
    setBusy(true); setBatch(null); setQrUri(null);
    try {
      const record = await responseData(await fetch(`${API_URL}/api/batches/${encodeURIComponent(clean)}`));
      setBatch(record); setToken(clean); setCameraMode(false); setTab("trace");
    } catch (error) {
      Alert.alert("Batch not found", String(error));
    } finally { setBusy(false); }
  }

  function handleQr(data: string) {
    if (scanHandled.current) return;
    scanHandled.current = true;
    setCameraMode(false);
    const clean = data.trim().replace(/\/$/, "").split("/").pop() ?? data.trim();
    setToken(clean);
    void lookupBatch(clean);
  }

  if (cameraMode) {
    return (
      <SafeAreaView style={styles.cameraPage}>
        <StatusBar barStyle="light-content" />
        <Text style={styles.cameraTitle}>Scan batch QR</Text>
        {!permission?.granted ? (
          <View style={styles.cameraPermission}>
            <Text style={styles.cameraHelp}>FishFresh needs camera permission to read a batch QR code.</Text>
            <Action title="Allow camera" onPress={requestPermission} />
          </View>
        ) : (
          <View style={styles.cameraFrame}>
            <CameraView style={StyleSheet.absoluteFill} barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
              onBarcodeScanned={({ data }) => handleQr(data)} />
            <View pointerEvents="none" style={styles.scanGuide} />
          </View>
        )}
        <Action title="Cancel scan" secondary onPress={() => setCameraMode(false)} />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.screen}>
      <StatusBar barStyle="dark-content" />
      <View style={styles.topbar}>
        <View style={styles.brandLine}>
          <View style={styles.brandIcon}><Text style={styles.brandEmoji}>🐟</Text></View>
          <View><Text style={styles.brand}>FishFresh</Text><Text style={styles.brandSub}>QUALITY • TRACEABILITY</Text></View>
        </View>
        <View style={styles.statusPill}>
          <View style={[styles.statusDot, apiStatus === "online" && styles.onlineDot, apiStatus === "offline" && styles.offlineDot]} />
          <Text style={styles.statusText}>{apiStatus === "online" ? "API online" : apiStatus === "checking" ? "Checking" : apiStatus === "unset" ? "Setup needed" : "API offline"}</Text>
        </View>
      </View>

      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        {tab === "scan" && <>
          <View style={styles.hero}>
            <Text style={styles.heroKicker}>SMART SEAFOOD WORKFLOW</Text>
            <Text style={styles.heroTitle}>A clearer view of every catch.</Text>
            <Text style={styles.heroBody}>Check photo quality and keep batch details easy to retrieve.</Text>
            <View style={styles.heroTag}><Text style={styles.heroTagText}>IMAGE CHECKS  /  QR TRACEABILITY</Text></View>
          </View>
          <SectionTitle eyebrow="01 / IMAGE" title="Fish photo check" detail="Capture a new photo or choose one from your gallery." />
          <View style={styles.card}>
            {photo ? <Image source={{ uri: photo.uri }} style={styles.photoPreview} /> : (
              <View style={styles.photoEmpty}><Text style={styles.photoGlyph}>◉</Text><Text style={styles.photoEmptyTitle}>No photo selected</Text><Text style={styles.muted}>Use a clear, well-lit fish photo.</Text></View>
            )}
            <View style={styles.buttonRow}>
              <View style={styles.buttonHalf}><Action title="Take photo" onPress={() => choosePhoto(true)} secondary disabled={busy} /></View>
              <View style={styles.buttonHalf}><Action title="Choose photo" onPress={() => choosePhoto(false)} secondary disabled={busy} /></View>
            </View>
            {!!photo && <Action title="Check image quality" onPress={checkPhoto} disabled={busy} />}
            {scanResult && <View style={styles.resultPanel}>
              <Text style={styles.resultTitle}>{scanResult.image_quality === "usable" ? "Photo quality looks usable" : "Retake recommended"}</Text>
              <Text style={styles.body}>{scanResult.message}</Text>
              <Text style={styles.metric}>Resolution: {scanResult.width} × {scanResult.height}</Text>
              {!!scanResult.issues?.length && scanResult.issues.map((issue, index) => <Text key={index} style={styles.issue}>• {issue}</Text>)}
              <Text style={styles.disclaimer}>{scanResult.disclaimer}</Text>
              <Text style={styles.tiny}>Visual model status: {scanResult.model_status}</Text>
              {scanResult.visual_assessment && <View style={styles.modelPanel}>
                <Text style={styles.resultTitle}>Experimental visual estimate: {scanResult.visual_assessment.label.replace("_", " ")}</Text>
                <Text style={styles.metric}>Top class confidence: {(scanResult.visual_assessment.confidence * 100).toFixed(1)}%</Text>
                {Object.entries(scanResult.visual_assessment.class_probabilities).map(([name, probability]) =>
                  <Text key={name} style={styles.tiny}>{name.replace("_", " ")}: {(probability * 100).toFixed(1)}%</Text>
                )}
                <Text style={styles.disclaimer}>{scanResult.visual_assessment.interpretation}</Text>
              </View>}
              {scanResult.freshness_prediction && <View style={styles.modelPanel}>
                <Text style={styles.resultTitle}>Visual freshness estimate: {scanResult.freshness_prediction.label}</Text>
                <Text style={styles.metric}>Confidence: {(scanResult.freshness_prediction.confidence * 100).toFixed(1)}%</Text>
                {Object.entries(scanResult.freshness_prediction.probabilities).map(([name, probability]) =>
                  <Text key={name} style={styles.tiny}>{name}: {(probability * 100).toFixed(1)}%</Text>
                )}
              </View>}
            </View>}
          </View>
          <SectionTitle eyebrow="02 / TRACE" title="Track a fish batch" detail="Every registered batch gets a unique QR token." />
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Already have a QR code?</Text>
            <Text style={styles.body}>Scan it with your camera to retrieve the saved batch record.</Text>
            <Action title="Open QR scanner" onPress={() => { scanHandled.current = false; setCameraMode(true); }} disabled={busy} />
            <Action title="Register a new batch" secondary onPress={() => setTab("trace")} disabled={busy} />
          </View>
        </>}

        {tab === "trace" && <>
          <SectionTitle eyebrow="BATCH MANAGEMENT" title="Traceability" detail="Register a batch or retrieve an existing record." />
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Register new batch</Text>
            <Field label="Fish species *" value={species} onChangeText={setSpecies} />
            <Field label="Supplier name *" value={supplier} onChangeText={setSupplier} />
            <Field label="Landing date (YYYY-MM-DD)" value={landingDate} onChangeText={setLandingDate} />
            <Field label="Source location" value={sourceLocation} onChangeText={setSourceLocation} />
            <Field label="Notes" value={notes} onChangeText={setNotes} multiline />
            <Action title="Register batch & generate QR" onPress={registerBatch} disabled={busy} />
            {qrUri && <View style={styles.qrPanel}>
              <Text style={styles.cardTitle}>Batch QR generated</Text>
              <Image source={{ uri: qrUri }} style={styles.qrImage} />
              <Text style={styles.tiny}>Keep this code with the matching physical batch.</Text>
            </View>}
          </View>
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Find a batch</Text>
            <Field label="Batch token" value={token} onChangeText={setToken} />
            <Action title="Look up batch" onPress={() => lookupBatch()} disabled={busy || !token.trim()} />
            <Action title="Scan QR with camera" secondary onPress={() => { scanHandled.current = false; setCameraMode(true); }} disabled={busy} />
            {batch && <View style={styles.resultPanel}>
              <View style={styles.recordHeader}><Text style={styles.resultTitle}>Batch record</Text><Text style={styles.recordBadge}>FOUND</Text></View>
              {[
                ["Species", batch.species], ["Supplier", batch.supplier],
                ["Landing date", batch.landing_date], ["Source", batch.source_location],
                ["Notes", batch.notes], ["Created", batch.created_at], ["Token", batch.token]
              ].map(([label, value]) => <View key={label} style={styles.recordRow}>
                <Text style={styles.recordLabel}>{label}</Text><Text style={styles.recordValue}>{value || "—"}</Text>
              </View>)}
            </View>}
          </View>
        </>}

        {tab === "about" && <>
          <SectionTitle eyebrow="PROJECT NOTES" title="About FishFresh" detail="A prototype for visual image checks and batch traceability." />
          <View style={styles.card}>
            <Text style={styles.cardTitle}>What works in this version</Text>
            {["Phone camera and gallery photo selection", "Image resolution, blur and brightness checks", "Fish batch registration through the API", "QR generation and QR camera scanning", "Batch record lookup by QR token or manual entry"].map(item => <Text key={item} style={styles.feature}>✓  {item}</Text>)}
          </View>
          <View style={styles.warningPanel}>
            <Text style={styles.warningTitle}>Important limitation</Text>
            <Text style={styles.body}>The current system does not have a trained fish-freshness model. Image quality is not a freshness or food-safety test and cannot detect bacteria or toxins. A QR code retrieves stored information; it does not prove that the physical fish matches the record.</Text>
          </View>
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Backend connection</Text>
            <Text style={styles.body}>{API_URL || "Not configured"}</Text>
            <Text style={styles.tiny}>Set EXPO_PUBLIC_API_URL in mobile/.env before running or building the app.</Text>
          </View>
        </>}
      </ScrollView>

      {busy && <View style={styles.loading}><ActivityIndicator color="#087e78" /><Text style={styles.loadingText}>Working…</Text></View>}
      <View style={styles.nav}>
        {([["scan", "⌕", "Scan"], ["trace", "▤", "Trace"], ["about", "ⓘ", "About"]] as const).map(([key, icon, label]) => (
          <TouchableOpacity key={key} style={styles.navItem} onPress={() => setTab(key)}>
            <Text style={[styles.navIcon, tab === key && styles.navActive]}>{icon}</Text>
            <Text style={[styles.navLabel, tab === key && styles.navActive]}>{label}</Text>
            {tab === key && <View style={styles.navIndicator} />}
          </TouchableOpacity>
        ))}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#f4f8f7" },
  topbar: { paddingHorizontal: 20, paddingTop: 10, paddingBottom: 14, flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  brandLine: { flexDirection: "row", alignItems: "center", gap: 10 },
  brandIcon: { width: 42, height: 42, borderRadius: 14, backgroundColor: "#d9efea", alignItems: "center", justifyContent: "center" },
  brandEmoji: { fontSize: 22 },
  brand: { fontSize: 20, fontWeight: "800", color: "#123c40", letterSpacing: -0.5 },
  brandSub: { fontSize: 8, letterSpacing: 1.5, color: "#66827e", fontWeight: "700", marginTop: 2 },
  statusPill: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: "#e9f0ee", borderRadius: 20, paddingHorizontal: 10, paddingVertical: 7 },
  statusDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: "#a18a50" },
  onlineDot: { backgroundColor: "#169b68" }, offlineDot: { backgroundColor: "#d45b54" },
  statusText: { fontSize: 10, color: "#48625f", fontWeight: "700" },
  content: { paddingHorizontal: 18, paddingBottom: 24, gap: 16 },
  hero: { backgroundColor: "#123f43", borderRadius: 22, padding: 22, overflow: "hidden", gap: 10 },
  heroKicker: { color: "#8ce0cb", fontSize: 9, fontWeight: "800", letterSpacing: 1.8 },
  heroTitle: { color: "#ffffff", fontSize: 27, lineHeight: 32, fontWeight: "800", maxWidth: 280 },
  heroBody: { color: "#c5ded9", fontSize: 13, lineHeight: 20, maxWidth: 290 },
  heroTag: { alignSelf: "flex-start", marginTop: 5, borderWidth: 1, borderColor: "#477c78", paddingVertical: 7, paddingHorizontal: 10, borderRadius: 7 },
  heroTagText: { color: "#a9e8d9", fontSize: 8, fontWeight: "800", letterSpacing: 1 },
  sectionTitle: { gap: 4, marginTop: 3 },
  eyebrow: { color: "#13877e", fontSize: 9, fontWeight: "800", letterSpacing: 1.7 },
  sectionHeading: { color: "#163e42", fontSize: 21, fontWeight: "800", letterSpacing: -0.4 },
  muted: { color: "#708581", fontSize: 12, lineHeight: 18 },
  card: { backgroundColor: "#ffffff", borderRadius: 17, padding: 16, gap: 13, borderWidth: 1, borderColor: "#e4eeeb" },
  cardTitle: { color: "#1b4548", fontSize: 16, fontWeight: "800" },
  body: { color: "#617571", fontSize: 12, lineHeight: 19 },
  photoEmpty: { height: 170, backgroundColor: "#f1f7f5", borderRadius: 12, alignItems: "center", justifyContent: "center", gap: 5 },
  photoGlyph: { fontSize: 32, color: "#78aaa0" },
  photoEmptyTitle: { fontSize: 14, color: "#315b56", fontWeight: "700" },
  photoPreview: { width: "100%", height: 210, borderRadius: 12, resizeMode: "cover" },
  buttonRow: { flexDirection: "row", gap: 9 },
  buttonHalf: { flex: 1 },
  action: { backgroundColor: "#087e78", borderRadius: 10, paddingVertical: 13, paddingHorizontal: 14, alignItems: "center", justifyContent: "center" },
  secondaryAction: { backgroundColor: "#eaf3f1", borderWidth: 1, borderColor: "#d5e8e3" },
  actionText: { color: "#ffffff", fontWeight: "800", fontSize: 12 },
  secondaryText: { color: "#17635d" },
  disabled: { opacity: 0.45 },
  resultPanel: { backgroundColor: "#eff7f4", borderRadius: 12, padding: 13, gap: 8 },
  modelPanel: { backgroundColor: "#e3f0ed", borderRadius: 10, padding: 10, gap: 5 },
  resultTitle: { color: "#17584f", fontWeight: "800", fontSize: 15 },
  metric: { color: "#3b6c63", fontSize: 11, fontWeight: "700" },
  issue: { color: "#895d2d", fontSize: 12, lineHeight: 18 },
  disclaimer: { color: "#8c542c", fontSize: 11, lineHeight: 17 },
  tiny: { color: "#83938f", fontSize: 10, lineHeight: 15 },
  fieldWrap: { gap: 6 },
  fieldLabel: { color: "#49635e", fontSize: 11, fontWeight: "700" },
  input: { borderWidth: 1, borderColor: "#dce8e4", borderRadius: 9, paddingHorizontal: 12, paddingVertical: 11, color: "#183e3e", backgroundColor: "#fbfdfc", fontSize: 13 },
  multiline: { minHeight: 75, textAlignVertical: "top" },
  qrPanel: { alignItems: "center", gap: 8, paddingTop: 12, borderTopWidth: 1, borderTopColor: "#e3eeea" },
  qrImage: { width: 210, height: 210, resizeMode: "contain", backgroundColor: "#ffffff" },
  recordHeader: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  recordBadge: { color: "#087e78", backgroundColor: "#d8eee7", fontSize: 9, fontWeight: "900", paddingHorizontal: 8, paddingVertical: 5, borderRadius: 6 },
  recordRow: { borderTopWidth: 1, borderTopColor: "#dcebe5", paddingTop: 8, gap: 2 },
  recordLabel: { color: "#76908a", fontSize: 9, fontWeight: "800", textTransform: "uppercase" },
  recordValue: { color: "#234b46", fontSize: 12, fontWeight: "600" },
  feature: { color: "#43625b", fontSize: 12, lineHeight: 20 },
  warningPanel: { backgroundColor: "#fff5e9", borderColor: "#f1dfc8", borderWidth: 1, padding: 15, borderRadius: 14, gap: 8 },
  warningTitle: { color: "#94551f", fontWeight: "800", fontSize: 15 },
  loading: { position: "absolute", bottom: 82, alignSelf: "center", flexDirection: "row", alignItems: "center", gap: 9, backgroundColor: "#ffffff", borderRadius: 20, paddingVertical: 9, paddingHorizontal: 15, elevation: 4 },
  loadingText: { color: "#315d56", fontSize: 11, fontWeight: "700" },
  nav: { flexDirection: "row", backgroundColor: "#ffffff", borderTopWidth: 1, borderTopColor: "#e3ece9", paddingTop: 7, paddingBottom: 7 },
  navItem: { flex: 1, alignItems: "center", gap: 2 },
  navIcon: { color: "#8aa09a", fontSize: 19, fontWeight: "700" },
  navLabel: { color: "#8aa09a", fontSize: 9, fontWeight: "700" },
  navActive: { color: "#087e78" },
  navIndicator: { width: 18, height: 3, borderRadius: 2, backgroundColor: "#087e78", marginTop: 2 },
  cameraPage: { flex: 1, backgroundColor: "#102b2d", padding: 18, justifyContent: "space-between" },
  cameraTitle: { color: "#ffffff", fontSize: 21, fontWeight: "800", marginTop: 12 },
  cameraFrame: { height: "68%", borderRadius: 18, overflow: "hidden" },
  scanGuide: { position: "absolute", width: 220, height: 220, borderWidth: 2, borderColor: "#72e0c1", borderRadius: 18, alignSelf: "center", top: "25%" },
  cameraPermission: { gap: 16 },
  cameraHelp: { color: "#d7e7e2", fontSize: 14, lineHeight: 21 }
});
