import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

const AuthContext = createContext(null);
const load = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const parseJson = async (r, fallback) => {
  const text = await r.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!r.ok) throw new Error(data?.message || (r.status >= 500 && !data ? "Server backend tidak merespons (port 5000). Pastikan backend Flask berjalan." : fallback));
  if (!data) throw new Error("Respons server kosong.");
  return data;
};

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem("access_token"));
  const [user, setUser] = useState(() => load("auth_user"));
  const [profile, setProfile] = useState(() => load("auth_profile"));
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const clearSession = useCallback(() => {
    setToken(null); setUser(null); setProfile(null); setNotifications([]); setUnreadCount(0);
    ["access_token", "auth_user", "auth_profile", "rijemaUser"].forEach((k) => localStorage.removeItem(k));
  }, []);
  const save = (result) => {
    setToken(result.access_token); setUser(result.user); setProfile(result.profile);
    localStorage.setItem("access_token", result.access_token);
    localStorage.setItem("auth_user", JSON.stringify(result.user));
    localStorage.setItem("auth_profile", JSON.stringify(result.profile));
    localStorage.setItem("rijemaUser", JSON.stringify(result.profile));
  };
  const authFetch = useCallback(async (url, options = {}) => {
    const response = await fetch(url, {
      ...options,
      headers: {
        ...(options.body && !(options.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
    if (response.status === 401) {
      clearSession();
      throw new Error("Sesi berakhir. Silakan masuk kembali.");
    }
    return response;
  }, [token, clearSession]);
  const login = async (email, password) => { const r = await fetch("/api/auth/login", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({email,password}) }); const data = await parseJson(r, "Email atau password salah."); save(data); return data; };
  const register = async (payload) => { const r = await fetch("/api/auth/register", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload) }); const data = await parseJson(r, "Pendaftaran gagal."); save(data); return data; };
  const logout = clearSession;
  const updateProfile = async (values) => { const r=await authFetch("/api/auth/profile",{method:"PUT",body:JSON.stringify(values)});const data=await parseJson(r,"Profil gagal diperbarui.");setProfile(data.profile);localStorage.setItem("auth_profile",JSON.stringify(data.profile));return data.profile; };
  const refreshNotifications=useCallback(async()=>{if(!token)return;try{const r=await authFetch("/api/notifications");if(r.ok){const d=await r.json();setNotifications(d.notifications||[]);setUnreadCount(d.unread_count||0);}}catch{/* retry next interval */}},[token,authFetch]);
  useEffect(()=>{if(!token)return undefined;refreshNotifications();const id=setInterval(refreshNotifications,15000);return()=>clearInterval(id);},[token,refreshNotifications]);
  const markAsRead=async(id)=>{await authFetch(`/api/notifications/${id}/read`,{method:"PATCH"});refreshNotifications();};
  const markAllAsRead=async()=>{await authFetch("/api/notifications/read-all",{method:"PATCH"});refreshNotifications();};
  const value=useMemo(()=>({token,user,profile,login,register,logout,updateProfile,authFetch,notifications,unreadCount,markAsRead,markAllAsRead}),[token,user,profile,authFetch,notifications,unreadCount]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
export const useAuth=()=>{const value=useContext(AuthContext);if(!value)throw new Error("useAuth harus berada dalam AuthProvider");return value;};
