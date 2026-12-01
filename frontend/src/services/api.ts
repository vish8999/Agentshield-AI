import axios from 'axios'

export const api = axios.create({ baseURL: window.location.hostname === 'localhost' ? 'http://localhost:8000' : 'http://127.0.0.1:8000', withCredentials:true, timeout: 6000 })
