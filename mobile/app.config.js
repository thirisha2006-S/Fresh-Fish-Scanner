export default ({ config }) => ({
  ...config,
  android: {
    ...config.android,
    usesCleartextTraffic: process.env.FISHFRESH_ALLOW_CLEARTEXT === "true",
  },
});
