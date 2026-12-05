// Backend and dashboard are served on the same machine by default.
export function defaultBackendOrigin(location) {
  const host = location.hostname || "127.0.0.1";
  return `${location.protocol === "https:" ? "https:" : "http:"}//${host}:5000`;
}
