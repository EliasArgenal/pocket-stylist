import axios from "axios";

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api",
});

const devToken = import.meta.env.VITE_API_TOKEN;
if (devToken) {
  apiClient.defaults.headers.common.Authorization = `Token ${devToken}`;
}

export default apiClient;
