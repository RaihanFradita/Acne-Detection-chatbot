import { useState, useRef, useEffect } from "react";
import { Link } from "react-router-dom";
import { useCart } from "../context/CartContext";
import { useAuth } from "../context/AuthContext";
import NavbarTools from "../components/NavbarTools";
import {
  Send,
  RefreshCw,
  AlertCircle,
  Loader2,
  Wifi,
  WifiOff,
  Sliders,
  Sparkles,
  CheckCircle2,
  History,
  Menu,
  Plus,
  X,
} from "lucide-react";

import "../styles/chatbot.css";

const INITIAL_QUICK_REPLIES = [
  { icon: "🔍", label: "Konsultasi masalah kulit saya" },
  { icon: "🔴", label: "Kulit saya berjerawat dan kemerahan" },
  { icon: "✨", label: "Wajah saya berminyak dan kusam" },
  { icon: "💧", label: "Kulit saya kering dan mengelupas" },
  { icon: "🧴", label: "Rekomendasikan produk yang ada di toko" },
  { icon: "☀️", label: "Ada sunscreen?" },
];

const SLIDER_FIELDS = [
  {
    key: "jerawat",
    label: "Jerawat / Bruntusan / Komedo",
    hintLeft: "Tidak ada",
    hintRight: "Sangat parah",
  },
  {
    key: "iritasi",
    label: "Kemerahan / Iritasi / Perih",
    hintLeft: "Tidak ada",
    hintRight: "Sangat meradang",
  },
  {
    key: "keminyakan",
    label: "Minyak Berlebih di Wajah",
    hintLeft: "Normal",
    hintRight: "Sangat berminyak",
  },
  {
    key: "kekeringan",
    label: "Kulit Kering / Ketarik / Mengelupas",
    hintLeft: "Lembap",
    hintRight: "Sangat kering",
  },
];

const SCALE_LABELS = [
  "Tidak mengalami",
  "Sangat ringan",
  "Ringan",
  "Sedang",
  "Berat",
  "Sangat parah",
];

const VAR_LABELS = {
  jerawat: "Jerawat",
  iritasi: "Kemerahan/Iritasi",
  keminyakan: "Keminyakan",
  kekeringan: "Kekeringan",
  normal: "Kulit Seimbang",
};

const initialMessage = {
  id: 1,
  sender: "bot",
  text: (
    <>
      Halo kak! Selamat datang di ruang konsultasi{" "}
      <strong>Rijema Dira.</strong>
      <br />
      <br />
      Kamu tidak perlu repot mengetik panjang lebar — pilih menu di bawah ini
      atau sampaikan keluhan singkatmu. Sebelum memberi solusi, Rijema Dira akan
      menanyakan skala keparahan keluhanmu (<strong>0/5 – 5/5</strong>) lalu
      menganalisisnya menggunakan metode <strong>Logika Fuzzy Mamdani</strong>.
    </>
  ),
  quickReplies: INITIAL_QUICK_REPLIES,
};

function renderFormattedText(content) {
  if (typeof content !== "string") return content;
  const parts = content.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={idx}>{part.slice(2, -2)}</strong>
    ) : (
      part
    ),
  );
}

async function sendToBackend(
  authFetch,
  message,
  conversationId,
  options = {},
) {
  const payload = {
    message,
    conversation_id: conversationId,
    client_request_id: globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`,
    interactive: true,
    ...(options.action ? { action: options.action } : {}),
    ...(options.symptom_updates ? { symptom_updates: options.symptom_updates } : {}),
    ...(options.severities ? { severities: options.severities } : {}),
  };
  const res = await authFetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!res.ok || !data?.ok) {
    throw new Error(
      data?.reply ||
        "Server backend belum merespons. Pastikan backend Flask berjalan di port 5000.",
    );
  }

  return {
    reply: data.reply,
    products: Array.isArray(data.products) ? data.products : [],
    promptSliders: data.prompt_sliders || null,
    fuzzyDetail: data.fuzzy_detail || null,
    quickReplies: Array.isArray(data.quick_replies) ? data.quick_replies : [],
    isFallback: Boolean(data.is_fallback),
    conversation: data.conversation || null,
    savedMessage: data.message || null,
    assessment: data.assessment || null,
  };
}

const formatPrice = (price) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    maximumFractionDigits: 0,
  }).format(Number(price));

async function checkHealth(authFetch) {
  try {
    const res = await authFetch("/api/health");
    return await res.json();
  } catch {
    return { backend: false, ollama: false };
  }
}

function SymptomSliderCard({ initialValues, disabled, submitted, onSubmit }) {
  const [values, setValues] = useState(() => ({
    jerawat: initialValues?.jerawat ?? 0,
    iritasi: initialValues?.iritasi ?? 0,
    keminyakan: initialValues?.keminyakan ?? 0,
    kekeringan: initialValues?.kekeringan ?? 0,
  }));

  const handleChange = (key, nextVal) => {
    if (disabled || submitted) return;
    setValues((prev) => ({ ...prev, [key]: Number(nextVal) }));
  };

  return (
    <div className={`fuzzy-slider-card${submitted ? " is-submitted" : ""}`}>
      <div className="fuzzy-slider-header">
        <Sliders size={15} />
        <span>Penilaian Keparahan Gejala (Skala 0/5 – 5/5)</span>
      </div>

      <div className="fuzzy-slider-list">
        {SLIDER_FIELDS.map((field) => {
          const val = values[field.key];
          const pct = (val / 5) * 100;
          return (
            <div className="fuzzy-slider-row" key={field.key}>
              <div className="fuzzy-slider-top">
                <label htmlFor={`slider-${field.key}`}>{field.label}</label>
                <span className={`fuzzy-scale-badge level-${val}`}>
                  {val}/5 · {SCALE_LABELS[val]}
                </span>
              </div>

              <input
                id={`slider-${field.key}`}
                type="range"
                min="0"
                max="5"
                step="1"
                value={val}
                disabled={disabled || submitted}
                onChange={(e) => handleChange(field.key, e.target.value)}
                style={{
                  background: `linear-gradient(to right, #d98e89 0%, #c96f69 ${pct}%, #efe2dc ${pct}%, #efe2dc 100%)`,
                }}
              />

              <div className="fuzzy-slider-ticks">
                <span>0 · {field.hintLeft}</span>
                <span>1</span>
                <span>2</span>
                <span>3</span>
                <span>4</span>
                <span>5 · {field.hintRight}</span>
              </div>
            </div>
          );
        })}
      </div>

      {submitted ? (
        <div className="fuzzy-slider-done">
          <CheckCircle2 size={15} />
          <span>Skala keluhan sudah dikirim ke mesin Fuzzy Mamdani</span>
        </div>
      ) : (
        <button
          type="button"
          className="fuzzy-submit-btn"
          disabled={disabled}
          onClick={() => onSubmit(values)}
        >
          <Sparkles size={15} />
          Analisis Kondisi Kulit (Fuzzy Mamdani)
        </button>
      )}
    </div>
  );
}

function FuzzyDetailPanel({ detail }) {
  if (!detail) return null;
  const score = Number(detail.skor_centroid || 0);
  const severity = detail.tingkat_masalah || "ringan";
  const sliders5 = detail.sliders_5 || {};
  const inputs10 = detail.inputs_10 || {};
  const fuzzifikasi = detail.fuzzifikasi || {};
  const rules = detail.aturan_aktif || [];

  return (
    <div className="mamdani-card">
      <div className="mamdani-summary">
        <div>
          <span className="mamdani-eyebrow">HASIL LOGIKA FUZZY MAMDANI</span>
          <h4>
            Tingkat Masalah:{" "}
            <span className={`severity-pill ${severity}`}>
              {severity.toUpperCase()}
            </span>
          </h4>
        </div>
        <div className="mamdani-score-box">
          <strong>{score}</strong>
          <span>/ 100 (Centroid)</span>
        </div>
      </div>

      <div className="mamdani-meter">
        <div
          className={`mamdani-meter-fill ${severity}`}
          style={{ width: `${Math.min(100, Math.max(4, score))}%` }}
        />
      </div>
      <div className="mamdani-meter-legend">
        <span>0 · Ringan (&lt;35)</span>
        <span>Sedang (35–64.9)</span>
        <span>Berat (≥65) · 100</span>
      </div>

      <details className="mamdani-details" open>
        <summary>
          Lihat Cara Berpikir Mesin Fuzzy Mamdani (Fuzzifikasi → Rule →
          Defuzzifikasi)
        </summary>

        <div className="mamdani-step">
          <strong>1. Fuzzifikasi (Derajat Keanggotaan μ)</strong>
          <div className="mamdani-fuzz-grid">
            {["jerawat", "iritasi", "keminyakan", "kekeringan"].map((key) => {
              const deg = fuzzifikasi[key] || {};
              return (
                <div className="mamdani-fuzz-item" key={key}>
                  <div className="mamdani-fuzz-title">
                    <span>{VAR_LABELS[key]}</span>
                    <code>
                      {sliders5[key] ?? 0}/5 → {inputs10[key] ?? 0}/10
                    </code>
                  </div>
                  <div className="mamdani-mu-tags">
                    <span className={deg.rendah > 0 ? "active" : ""}>
                      μRendah: {deg.rendah ?? 0}
                    </span>
                    <span className={deg.sedang > 0 ? "active" : ""}>
                      μSedang: {deg.sedang ?? 0}
                    </span>
                    <span className={deg.tinggi > 0 ? "active" : ""}>
                      μTinggi: {deg.tinggi ?? 0}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="mamdani-step">
          <strong>
            2. Evaluasi Aturan Mamdani (Implikasi MIN & Agregasi MAX)
          </strong>
          <ul className="mamdani-rule-list">
            {rules.map((r, idx) => (
              <li key={idx}>
                <code>α = {r.alpha}</code>
                <span>{r.rule}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="mamdani-step">
          <strong>3. Defuzzifikasi Centroid & Fokus</strong>
          <p>
            Titik pusat area agregasi menghasilkan nilai tegas{" "}
            <strong>{score}/100</strong> (kategori{" "}
            <strong>{severity}</strong>, gejala dominan:{" "}
            <strong>{VAR_LABELS[detail.gejala_dominan] || detail.gejala_dominan}</strong>
            ).
          </p>
        </div>
      </details>
    </div>
  );
}

function mapMessagesFromApi(items) {
  return (items || []).map((item) => {
    const metadata = item.metadata || {};
    return {
      id: item.id,
      sender: item.sender === "assistant" ? "bot" : "user",
      text: item.content,
      products: metadata.products || [],
      promptSliders: metadata.prompt_sliders || null,
      fuzzyDetail: metadata.fuzzy_detail || null,
      quickReplies: metadata.quick_replies || [],
      time: item.created_at
        ? new Date(item.created_at).toLocaleTimeString("id-ID", {
            hour: "2-digit",
            minute: "2-digit",
          })
        : "",
    };
  });
}

function formatConversationDate(isoString) {
  if (!isoString) return "";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString("id-ID", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function Chatbot() {
  const { addToCart } = useCart();
  const { authFetch } = useAuth();
  const [conversationId, setConversationId] = useState(null);
  const [conversation, setConversation] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([
    { ...initialMessage, time: "Hari ini" },
  ]);

  const [input, setInput] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [isRestoring, setIsRestoring] = useState(true);
  const [backendStatus, setBackendStatus] = useState({
    backend: null,
    ollama: null,
  });
  const bottomRef = useRef(null);
  const conversationRef = useRef(conversationId);
  const sendingRef = useRef(false);
  const conversationCache = useRef(new Map());

  useEffect(() => {
    let active = true;
    checkHealth(authFetch).then((status) => { if (active) setBackendStatus(status); });
    const interval = setInterval(() => {
      checkHealth(authFetch).then((status) => { if (active) setBackendStatus(status); });
    }, 30000);
    const restore = async () => {
      try {
        const listResponse = await authFetch("/api/conversations");
        const listData = await listResponse.json();
        if (!listResponse.ok) throw new Error(listData?.message || "Percakapan gagal dimuat.");
        let list = listData.conversations || [];
        let activeConversation = list[0];
        if (!activeConversation) {
          const createResponse = await authFetch("/api/conversations", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
          const created = await createResponse.json();
          if (!createResponse.ok) throw new Error(created?.message || "Percakapan gagal dibuat.");
          activeConversation = created.conversation;
          list = [activeConversation];
        }
        const detailResponse = await authFetch(`/api/conversations/${activeConversation.id}`);
        const detail = await detailResponse.json();
        if (!detailResponse.ok) throw new Error(detail?.message || "Riwayat percakapan gagal dimuat.");
        if (!active) return;
        setConversations(list);
        conversationRef.current = activeConversation.id;
        setConversationId(activeConversation.id);
        setConversation(detail.conversation);
        const restored = mapMessagesFromApi(detail.messages);
        const restoredMessages = restored.length ? restored : [{ ...initialMessage, time: "Hari ini" }];
        conversationCache.current.set(activeConversation.id, { conversation: detail.conversation, messages: restoredMessages });
        setMessages(restoredMessages);
      } catch (error) {
        if (active) setMessages([{ id: Date.now(), sender: "bot", isError: true, text: error.message || "Riwayat percakapan gagal dimuat." }]);
      } finally {
        if (active) setIsRestoring(false);
      }
    };
    restore();
    return () => { active = false; clearInterval(interval); };
  }, [authFetch]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isTyping]);

  const sendMessage = async (text, sourceMsgId = null, options = {}) => {
    const message = text.trim();
    if (!message || isTyping || isRestoring || sendingRef.current || !conversationId) return;
    sendingRef.current = true;

    const userMessage = {
      id: Date.now(), sender: "user", text: message, time: new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }),
    };
    const cached = conversationCache.current.get(conversationId);
    const priorMessages = (cached?.messages || messages).map((item) =>
      sourceMsgId && item.id === sourceMsgId ? { ...item, sliderSubmitted: true } : item,
    );
    conversationCache.current.set(conversationId, {
      conversation: cached?.conversation || conversation,
      messages: [...priorMessages, userMessage],
    });
    setMessages((prev) => [
      ...prev.map((m) =>
        sourceMsgId && m.id === sourceMsgId ? { ...m, sliderSubmitted: true } : m,
      ),
      userMessage,
    ]);

    setInput("");
    setIsTyping(true);
    const sentConversationId = conversationId;

    try {
      const result = await sendToBackend(
        authFetch,
        message,
        sentConversationId,
        options,
      );
      if (conversationRef.current !== sentConversationId) return;
      setConversation(result.conversation);
      if (result.conversation) {
        setConversations((prev) => [result.conversation, ...prev.filter((item) => item.id !== result.conversation.id)]);
      }

      const botMessage = {
        id: Date.now() + 1,
        sender: "bot",
        text: result.reply,
        products: result.products,
        promptSliders: result.promptSliders,
        fuzzyDetail: result.fuzzyDetail,
        quickReplies: result.quickReplies,
        isFallback: result.isFallback,
        time: new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }),
      };
      const cached = conversationCache.current.get(sentConversationId);
      conversationCache.current.set(sentConversationId, {
        conversation: result.conversation || cached?.conversation,
        messages: [...(cached?.messages || messages), botMessage],
      });
      setMessages((prev) => [
        ...prev,
        botMessage,
      ]);
    } catch (error) {
      if (conversationRef.current !== sentConversationId) return;
      const errorMessage = {
        id: Date.now() + 1, sender: "bot", isError: true,
        text: error.message || "Gagal menghubungi server. Pastikan backend sudah berjalan.",
        time: new Date().toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" }),
      };
      const cached = conversationCache.current.get(sentConversationId);
      conversationCache.current.set(sentConversationId, {
        conversation: cached?.conversation || conversation,
        messages: [...(cached?.messages || messages), errorMessage],
      });
      setMessages((prev) => [
        ...prev,
        errorMessage,
      ]);
    } finally {
      sendingRef.current = false;
      if (conversationRef.current === sentConversationId) setIsTyping(false);
    }
  };

  const handleSliderSubmit = (msgId, sliderValues) => {
    const summary = [
      `Kemerahan ${sliderValues.iritasi}/5`,
      `Jerawat ${sliderValues.jerawat}/5`,
      `Minyak Berlebih ${sliderValues.keminyakan}/5`,
      `Kulit Kering ${sliderValues.kekeringan}/5`,
    ].join(", ");
    const severities = {
      acne: sliderValues.jerawat,
      redness: sliderValues.iritasi,
      oiliness: sliderValues.keminyakan,
      dryness: sliderValues.kekeringan,
    };
    sendMessage(summary, msgId, { action: "submit_severity", severities });
  };

  const selectConversation = async (targetId) => {
    if (!targetId || targetId === conversationId || targetId === conversationRef.current || isTyping || isRestoring) return;
    const cached = conversationCache.current.get(targetId);
    if (cached) {
      conversationRef.current = targetId;
      setConversationId(targetId);
      setConversation(cached.conversation);
      setMessages(cached.messages);
      setInput("");
      return;
    }
    conversationCache.current.set(conversationId, { conversation, messages });
    setIsRestoring(true);
    try {
      const detailResponse = await authFetch(`/api/conversations/${targetId}`);
      const detail = await detailResponse.json();
      if (!detailResponse.ok) throw new Error(detail?.message || "Riwayat percakapan gagal dimuat.");
      conversationRef.current = targetId;
      setConversationId(targetId);
      setConversation(detail.conversation);
      const restored = mapMessagesFromApi(detail.messages);
      const restoredMessages = restored.length ? restored : [{ ...initialMessage, id: Date.now(), time: "Hari ini" }];
      conversationCache.current.set(targetId, { conversation: detail.conversation, messages: restoredMessages });
      setMessages(restoredMessages);
      setInput("");
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        { id: Date.now(), sender: "bot", isError: true, text: error.message || "Gagal memuat sesi percakapan." },
      ]);
    } finally {
      setIsRestoring(false);
    }
  };

  const newConversation = async () => {
    if (isTyping || isRestoring) return;
    setIsTyping(true);
    try {
      const response = await authFetch("/api/conversations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data?.message || "Percakapan baru gagal dibuat.");
      conversationRef.current = data.conversation.id;
      conversationCache.current.set(data.conversation.id, { conversation: data.conversation, messages: [{ ...initialMessage, id: Date.now(), time: "Hari ini" }] });
      setConversationId(data.conversation.id);
      setConversation(data.conversation);
      setConversations((prev) => [data.conversation, ...prev.filter((item) => item.id !== data.conversation.id)]);
      setMessages([{ ...initialMessage, id: Date.now(), time: "Hari ini" }]);
      setInput("");
    } catch (error) {
      setMessages((prev) => [...prev, { id: Date.now(), sender: "bot", isError: true, text: error.message || "Percakapan baru gagal dibuat." }]);
    } finally {
      setIsTyping(false);
    }
  };

  const renderStatus = () => {
    if (backendStatus.backend === null) return null;

    if (!backendStatus.backend) {
      return (
        <div className="connection-status offline">
          <WifiOff size={14} />
          <span>
            Backend belum aktif — jalankan <code>start_backend.bat</code>
          </span>
        </div>
      );
    }

    if (!backendStatus.ollama) {
      return (
        <div className="connection-status warning">
          <AlertCircle size={14} />
          <span>
            Fuzzy Mamdani & Katalog aktif — jalankan <code>ollama serve</code>{" "}
            jika ingin tanya jawab artikel bebas
          </span>
        </div>
      );
    }

    return (
      <div className="connection-status online">
        <Wifi size={14} />
        <span>Terhubung — Mesin Fuzzy Mamdani & AI siap konsultasi</span>
      </div>
    );
  };

  return (
    <div className="chatbot-page">
      <header className="chatbot-header">
        <Link to="/dashboard" className="chatbot-brand">
          <img src="/rijema-logo-light.png" alt="Rijema Dira" />
        </Link>
        <NavbarTools />
      </header>

      <main className="chatbot-layout">
        {mobileMenuOpen && (
          <div
            className="chatbot-drawer-backdrop"
            onClick={() => setMobileMenuOpen(false)}
          />
        )}
        <aside className={`chatbot-sidebar${mobileMenuOpen ? " is-open" : ""}`}>
          <div className="chatbot-sidebar-mobile-bar">
            <span>Menu & Riwayat</span>
            <button
              type="button"
              className="chatbot-drawer-close"
              onClick={() => setMobileMenuOpen(false)}
              aria-label="Tutup menu"
            >
              <X size={18} />
            </button>
          </div>
          <div className="assistant-profile">
            <img
              className="assistant-avatar"
              src="/rijema-logo-login.png"
              alt="Logo Rijema Dira"
            />

            <h2>Asisten Konsultasi</h2>
            <p>Sistem Pakar Fuzzy Mamdani</p>

            <span className="online-status">
              <span></span>
              Aktif 24 Jam
            </span>
          </div>

          <div className="chat-history-panel">
            <div className="chat-history-header">
              <h3>
                <History size={15} />
                Riwayat Konsultasi
              </h3>
              <button
                type="button"
                className="history-new-btn"
                onClick={() => {
                  setMobileMenuOpen(false);
                  newConversation();
                }}
                disabled={isTyping || isRestoring}
                title="Buat sesi konsultasi baru"
              >
                <Plus size={14} />
                Baru
              </button>
            </div>

            <div className="history-list">
              {conversations.length === 0 ? (
                <p className="history-empty">Belum ada riwayat sesi.</p>
              ) : (
                conversations.map((item) => {
                  const isActive = item.id === conversationId;
                  const statusLabel = item.status === "completed" ? "Selesai" : "Aktif";
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`history-item${isActive ? " active" : ""}`}
                      onClick={() => {
                        setMobileMenuOpen(false);
                        selectConversation(item.id);
                      }}
                      disabled={isTyping || isRestoring}
                    >
                      <div className="history-item-top">
                        <span className="history-item-title">
                          {item.title || "Konsultasi Baru"}
                        </span>
                        <span className={`history-status-badge ${item.status === "completed" ? "done" : "open"}`}>
                          {statusLabel}
                        </span>
                      </div>
                      <small className="history-item-date">
                        {formatConversationDate(item.updated_at || item.created_at)}
                      </small>
                    </button>
                  );
                })
              )}
            </div>
          </div>
        </aside>

        <section className="chat-window">
          <div className="chat-window-header">
            <div className="chat-header-info">
              <button
                type="button"
                className="mobile-sidebar-toggle"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Buka topik dan riwayat konsultasi"
              >
                <Menu size={18} />
              </button>
              <div className="small-avatar">RD</div>

              <div>
                <h2>Rijema Dira Assistant</h2>
                <p>
                  <span></span> Konsultasi Kulit Berbasis Fuzzy Mamdani
                </p>
                {conversation?.status && <small>Tahap: {conversation.status.replaceAll("_", " ")}</small>}
              </div>
            </div>

            <button className="new-chat-button" onClick={newConversation}>
              <RefreshCw size={14} />
              Mulai Percakapan Baru
            </button>
          </div>

          {renderStatus()}

          <div className="chat-messages">
            {messages.map((message, index) => {
              const isLatestBot =
                message.sender === "bot" && index === messages.length - 1;
              return (
                <div
                  className={`message-row ${message.sender}${message.isError ? " error" : ""}`}
                  key={message.id}
                >
                  {message.sender === "bot" && (
                    <div
                      className={`message-avatar${message.isError ? " error-avatar" : ""}`}
                    >
                      {message.isError ? "!" : "RD"}
                    </div>
                  )}

                  <div className="message-content">
                    <div
                      className={`message-bubble${message.isError ? " error-bubble" : ""}`}
                    >
                      {message.title && <h3>{message.title}</h3>}

                      <div style={{ whiteSpace: "pre-wrap" }}>
                        {renderFormattedText(message.text)}
                      </div>

                      {message.promptSliders && (
                        <SymptomSliderCard
                          initialValues={message.promptSliders}
                          disabled={isTyping || isRestoring}
                          submitted={Boolean(message.sliderSubmitted)}
                          onSubmit={(vals) =>
                            handleSliderSubmit(message.id, vals)
                          }
                        />
                      )}

                      {message.fuzzyDetail && (
                        <FuzzyDetailPanel detail={message.fuzzyDetail} />
                      )}

                      {message.products?.length > 0 && (
                        <div className="chat-product-cards">
                          {message.products.map((product) => (
                            <article
                              className="chat-product-card"
                              key={product.id}
                            >
                              <img
                                src={product.image}
                                alt={product.name}
                                loading="lazy"
                              />
                              <div className="chat-product-card-body">
                                <span>{product.category}</span>
                                <h4>{product.name}</h4>
                                <strong>{formatPrice(product.price)}</strong>
                                <p>{product.description}</p>
                                {product.skin && (
                                  <small>
                                    Metadata kulit toko: {product.skin}
                                  </small>
                                )}
                                <div className="chat-product-card-actions">
                                  <Link
                                    to={`/produk?product=${encodeURIComponent(product.id)}`}
                                  >
                                    Lihat detail
                                  </Link>
                                  <button
                                    type="button"
                                    onClick={() => addToCart(product)}
                                  >
                                    Tambah ke keranjang
                                  </button>
                                </div>
                              </div>
                            </article>
                          ))}
                        </div>
                      )}
                    </div>

                    {message.sender === "bot" &&
                      message.quickReplies?.length > 0 &&
                      isLatestBot && (
                        <div className="chat-quick-chips">
                          {message.quickReplies.map((chip, chipIdx) => (
                            <button
                              key={typeof chip === "string" ? chipIdx : `${chip.action || "topic"}-${chip.label}-${chipIdx}`}
                              type="button"
                              className="chat-quick-chip"
                              disabled={isTyping || isRestoring}
                              onClick={() => sendMessage(
                                typeof chip === "string" ? chip : chip.label,
                                null,
                                typeof chip === "string" || !chip.action ? {} : {
                                  action: chip.action,
                                  symptom_updates: chip.symptom_updates,
                                },
                              )}
                            >
                              {typeof chip !== "string" && chip.icon && <span>{chip.icon} </span>}
                              {typeof chip === "string" ? chip : chip.label}
                            </button>
                          ))}
                        </div>
                      )}

                    <span className="message-time">{message.time}</span>
                  </div>
                </div>
              );
            })}

            {isTyping && (
              <div className="message-row bot">
                <div className="message-avatar">RD</div>
                <div className="message-bubble typing-indicator">
                  <Loader2 size={14} className="spin-icon" />
                  Rijema Dira sedang memproses...
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          <div className="chat-input-area">
            <form
              className="chat-input-form"
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
            >
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Pilih menu di atas atau ketik keluhan singkatmu..."
                disabled={isTyping || isRestoring}
              />

              <button
                type="submit"
                aria-label="Kirim pesan"
                disabled={!input.trim() || isTyping || isRestoring}
              >
                <Send size={19} />
              </button>
            </form>

            <p className="chat-tips">
              💡 Klik <strong>Konsultasi masalah kulit saya</strong> untuk
              menggeser skala keparahan 0/5–5/5 dan melihat hasil perhitungan{" "}
              <strong>Fuzzy Mamdani</strong> secara langsung.
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}

export default Chatbot;
