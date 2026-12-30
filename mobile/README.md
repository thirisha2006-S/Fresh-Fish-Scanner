# FishFresh Mobile (Expo)

## Setup

```bash
cd mobile
npm install
```

Edit `API_URL` in `App.tsx`. Replace `YOUR_COMPUTER_LAN_IP` with your computer's local network IP, for example `http://192.168.1.10:8000`. The phone and computer must be on the same Wi-Fi network.

Then run:

```bash
npx expo start
```

Scan the Expo QR code using Expo Go. This first version supports selecting a photo from the gallery and scanning batch QR codes. Live fish-photo capture and a trained AI model are future tasks.
