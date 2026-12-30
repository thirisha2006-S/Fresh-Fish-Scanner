import React, { useState } from "react";
import {
  ActivityIndicator, Alert, Button, Image, SafeAreaView, ScrollView,
  StyleSheet, Text, TextInput, View
} from "react-native";
import { CameraView, useCameraPermissions } from "expo-camera";
import * as ImagePicker from "expo-image-picker";

const API_URL = "http://192.168.1.83:8000"; // Local testing only: phone and computer must be on the same Wi-Fi.

export default function App() {
  const [permission, requestPermission] = useCameraPermissions();
  const [photo, setPhoto] = useState<ImagePicker.ImagePickerAsset | null>(null);
  const [result, setResult] = useState<any>(null);
  const [token, setToken] = useState("");
  const [batch, setBatch] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [scanning, setScanning] = useState(false);

  async function choosePhoto() {
    const picked = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"], quality: 0.85
    });
    if (!picked.canceled) {
      setPhoto(picked.assets[0]);
      setResult(null);
    }
  }

  async function checkPhoto() {
    if (!photo) return;
    setBusy(true);
    try {
      const body = new FormData();
      body.append("image", {
        uri: photo.uri,
        name: photo.fileName ?? "fish-photo.jpg",
        type: photo.mimeType ?? "image/jpeg"
      } as any);
      const response = await fetch(`${API_URL}/api/scan/image`, {
        method: "POST", body
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Image check failed");
      setResult(data);
    } catch (error) {
      Alert.alert("Connection error", String(error));
    } finally {
      setBusy(false);
    }
  }

  async function lookupBatch(value = token) {
    if (!value.trim()) return;
    setBusy(true);
    try {
      const response = await fetch(`${API_URL}/api/batches/${encodeURIComponent(value.trim())}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Batch lookup failed");
      setBatch(data);
      setScanning(false);
    } catch (error) {
      Alert.alert("Batch lookup", String(error));
    } finally {
      setBusy(false);
    }
  }

  if (scanning) {
    return (
      <SafeAreaView style={styles.container}>
        <Text style={styles.title}>Scan batch QR</Text>
        {!permission?.granted ? (
          <Button title="Allow camera" onPress={requestPermission} />
        ) : (
          <CameraView
            style={styles.camera}
            barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
            onBarcodeScanned={({ data }) => {
              setScanning(false);
              setToken(data);
              lookupBatch(data);
            }}
          />
        )}
        <Button title="Cancel" onPress={() => setScanning(false)} />
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>🐟 FishFresh</Text>
        <Text style={styles.subtitle}>Visual image checks + batch traceability</Text>

        <View style={styles.card}>
          <Text style={styles.heading}>1. Fish image check</Text>
          <Button title="Choose fish photo" onPress={choosePhoto} />
          {photo && <Image source={{ uri: photo.uri }} style={styles.preview} />}
          {photo && <Button title="Check image quality" onPress={checkPhoto} />}
          {result && (
            <View style={styles.result}>
              <Text style={styles.heading}>{result.image_quality}</Text>
              <Text>{result.message}</Text>
              <Text>{result.disclaimer}</Text>
            </View>
          )}
        </View>

        <View style={styles.card}>
          <Text style={styles.heading}>2. QR batch lookup</Text>
          <Button title="Scan QR code" onPress={() => setScanning(true)} />
          <TextInput
            style={styles.input}
            placeholder="Or enter batch token"
            autoCapitalize="none"
            value={token}
            onChangeText={setToken}
          />
          <Button title="Look up batch" onPress={() => lookupBatch()} />
          {batch && <Text style={styles.result}>{JSON.stringify(batch, null, 2)}</Text>}
        </View>

        {busy && <ActivityIndicator size="large" />}
        <Text style={styles.disclaimer}>
          Prototype only. Image quality is not a freshness test and cannot prove food safety.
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
  preview: { width: "100%", height: 220, borderRadius: 10, resizeMode: "cover" },
  result: { backgroundColor: "#edf4f4", padding: 12, borderRadius: 8, gap: 8 },
  input: { backgroundColor: "white", borderColor: "#b8c9cc", borderWidth: 1, padding: 12, borderRadius: 8 },
  camera: { width: "100%", height: 440 },
  disclaimer: { color: "#8a4a20", fontSize: 12, lineHeight: 18 }
});
