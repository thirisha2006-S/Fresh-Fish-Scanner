import React, { useRef, useState } from "react";
import {
  ActivityIndicator, Alert, Button, Image, SafeAreaView, ScrollView,
  StyleSheet, Text, TextInput, View
} from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import * as ImagePicker from "expo-image-picker";

const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? "http://192.168.1.83:8000").replace(/\/$/, "");

async function readResponse(response: Response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`;
    throw new Error(message);
  }
  return data;
}

export default function App() {
  const [permission, requestPermission] = useCameraPermissions();
  const [photo, setPhoto] = useState<ImagePicker.ImagePickerAsset | null>(null);
  const [result, setResult] = useState<any>(null);
  const [token, setToken] = useState("");
  const [batch, setBatch] = useState<any>(null);
  const [qrUri, setQrUri] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [scanning, setScanning] = useState(false);
  const scanHandled = useRef(false);

  const [species, setSpecies] = useState("");
  const [supplier, setSupplier] = useState("");
  const [landingDate, setLandingDate] = useState("");
  const [sourceLocation, setSourceLocation] = useState("");
  const [notes, setNotes] = useState("");

  async function choosePhoto() {
    try {
      const picked = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"], quality: 0.85
      });
      if (!picked.canceled) {
        setPhoto(picked.assets[0]);
        setResult(null);
      }
    } catch (error) {
      Alert.alert("Photo selection failed", String(error));
    }
  }

  async function checkPhoto() {
    if (!photo || busy) return;
    setBusy(true);
    try {
      const body = new FormData();
      body.append("image", {
        uri: photo.uri,
        name: photo.fileName ?? "fish-photo.jpg",
        type: photo.mimeType ?? "image/jpeg"
      } as any);
      const response = await fetch(`${API_URL}/api/scan/image`, { method: "POST", body });
      setResult(await readResponse(response));
    } catch (error) {
      Alert.alert("Cannot check image", `${String(error)}\n\nCheck that the backend is running and the phone can reach ${API_URL}.`);
    } finally {
      setBusy(false);
    }
  }

  async function registerBatch() {
    if (busy) return;
    if (species.trim().length < 2 || supplier.trim().length < 2) {
      Alert.alert("Missing details", "Enter a fish species and supplier name (at least 2 characters each).");
      return;
    }
    setBusy(true);
    setBatch(null);
    setQrUri(null);
    try {
      const response = await fetch(`${API_URL}/api/batches`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          species: species.trim(),
          supplier: supplier.trim(),
          landing_date: landingDate.trim() || null,
          source_location: sourceLocation.trim() || null,
          notes: notes.trim() || null
        })
      });
      const created = await readResponse(response);
      setToken(created.token);
      const recordResponse = await fetch(`${API_URL}/api/batches/${encodeURIComponent(created.token)}`);
      setBatch(await readResponse(recordResponse));
      setQrUri(`${API_URL}${created.qr_path}`);
      Alert.alert("Batch registered", "Your batch record and QR code are ready.");
    } catch (error) {
      Alert.alert("Registration failed", `${String(error)}\n\nCheck the backend connection.`);
    } finally {
      setBusy(false);
    }
  }

  async function lookupBatch(value = token) {
    const cleanToken = value.trim();
    if (!cleanToken || busy) return;
    setBusy(true);
    setBatch(null);
    setQrUri(null);
    try {
      const response = await fetch(`${API_URL}/api/batches/${encodeURIComponent(cleanToken)}`);
      setBatch(await readResponse(response));
      setToken(cleanToken);
      setScanning(false);
    } catch (error) {
      Alert.alert("Batch lookup failed", `${String(error)}\n\nCheck the QR token and backend connection.`);
    } finally {
      setBusy(false);
    }
  }

  function handleBarcode(data: string) {
    if (scanHandled.current) return;
    scanHandled.current = true;
    setScanning(false);
    setToken(data);
    void lookupBatch(data);
  }

  if (scanning) {
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.title}>Scan batch QR</Text>
        {!permission?.granted ? (
          <View style={styles.permissionBox}>
            <Text style={styles.bodyText}>Camera access is needed to scan a batch QR code.</Text>
            <Button title="Allow camera" onPress={requestPermission} />
          </View>
        ) : (
          <CameraView
            style={styles.camera}
            barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
            onBarcodeScanned={({ data }) => handleBarcode(data)}
          />
        )}
        <Button title="Cancel" onPress={() => setScanning(false)} />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        <Text style={styles.title}>🐟 FishFresh</Text>
        <Text style={styles.subtitle}>Fish image checks and batch traceability</Text>

        <View style={styles.card}>
          <Text style={styles.heading}>1. Fish image check</Text>
          <Button title="Choose fish photo" onPress={choosePhoto} disabled={busy} />
          {photo && <Image source={{ uri: photo.uri }} style={styles.preview} />}
          {photo && <Button title="Check image quality" onPress={checkPhoto} disabled={busy} />}
          {result && (
            <View style={styles.result}>
              <Text style={styles.heading}>{result.image_quality}</Text>
              <Text style={styles.bodyText}>{result.message}</Text>
              {Array.isArray(result.issues) && result.issues.map((issue: string, index: number) => (
                <Text style={styles.bodyText} key={index}>• {issue}</Text>
              ))}
              <Text style={styles.bodyText}>{result.disclaimer}</Text>
              <Text style={styles.smallText}>Freshness model: {result.model_status ?? "not configured"}</Text>
            </View>
          )}
        </View>

        <View style={styles.card}>
          <Text style={styles.heading}>2. Register a fish batch</Text>
          <TextInput style={styles.input} placeholder="Fish species *" value={species} onChangeText={setSpecies} />
          <TextInput style={styles.input} placeholder="Supplier name *" value={supplier} onChangeText={setSupplier} />
          <TextInput style={styles.input} placeholder="Landing date (YYYY-MM-DD)" value={landingDate} onChangeText={setLandingDate} />
          <TextInput style={styles.input} placeholder="Source location" value={sourceLocation} onChangeText={setSourceLocation} />
          <TextInput style={[styles.input, styles.notes]} placeholder="Notes (optional)" value={notes} onChangeText={setNotes} multiline />
          <Button title="Register batch and create QR" onPress={registerBatch} disabled={busy} />
          {qrUri && (
            <View style={styles.qrBox}>
              <Text style={styles.heading}>Batch QR code</Text>
              <Image source={{ uri: qrUri }} style={styles.qrImage} />
              <Text style={styles.smallText}>Keep this QR code with the corresponding physical batch.</Text>
            </View>
          )}
        </View>

        <View style={styles.card}>
          <Text style={styles.heading}>3. Scan or look up a batch</Text>
          <Button title="Scan QR code" onPress={() => {
            scanHandled.current = false;
            setScanning(true);
          }} disabled={busy} />
          <TextInput
            style={styles.input}
            placeholder="Or enter batch token"
            autoCapitalize="none"
            autoCorrect={false}
            value={token}
            onChangeText={setToken}
          />
          <Button title="Look up batch" onPress={() => lookupBatch()} disabled={busy || !token.trim()} />
          {batch && (
            <View style={styles.result}>
              <Text style={styles.heading}>Batch record</Text>
              {Object.entries(batch).map(([key, value]) => (
                <Text style={styles.bodyText} key={key}>{key}: {String(value ?? "—")}</Text>
              ))}
            </View>
          )}
        </View>

        {busy && <ActivityIndicator size="large" />}
        <Text style={styles.smallText}>Backend: {API_URL}</Text>
        <Text style={styles.disclaimer}>
          Prototype only. Image quality is not a freshness test and cannot prove food safety.
          A QR lookup retrieves a stored record; it does not independently verify the fish.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#f4f7f8" },
  content: { padding: 20, gap: 16 },
  title: { fontSize: 30, fontWeight: "700", color: "#103b46" },
  subtitle: { color: "#52666b", marginBottom: 8 },
  card: { backgroundColor: "white", padding: 16, borderRadius: 14, gap: 12 },
  heading: { fontSize: 18, fontWeight: "700", color: "#153f48" },
  bodyText: { color: "#26383c", lineHeight: 20 },
  preview: { width: "100%", height: 220, borderRadius: 10, resizeMode: "cover" },
  result: { backgroundColor: "#edf4f4", padding: 12, borderRadius: 8, gap: 8 },
  input: { backgroundColor: "white", borderColor: "#b8c9cc", borderWidth: 1, padding: 12, borderRadius: 8 },
  notes: { minHeight: 72, textAlignVertical: "top" },
  camera: { width: "100%", height: 440 },
  permissionBox: { padding: 16, gap: 12 },
  qrBox: { alignItems: "center", gap: 8, paddingTop: 8 },
  qrImage: { width: 220, height: 220, resizeMode: "contain" },
  smallText: { color: "#647579", fontSize: 11 },
  disclaimer: { color: "#8a4a20", fontSize: 12, lineHeight: 18 }
});
