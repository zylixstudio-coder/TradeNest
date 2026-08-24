import axios from "axios";

// Dev: use `/api` (Vite proxies to Flask; avoids self-signed HTTPS errors in the browser).
// Prod / remote UI: set VITE_API_BASE_URL=https://116.202.210.102:20267/api in .env
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "/api",
  timeout: 15000,
});
