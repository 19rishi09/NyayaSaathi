// Set VITE_API_URL in .env (e.g. https://your-api.onrender.com). Defaults to local dev server.
export const API_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8000"
).replace(/\/+$/, "")

const TOKEN_KEY = "nyaya_token"

// Browser storage can be blocked (private mode, strict settings). It must never crash the app.
export const storage = {
  get: (key) => {
    try {
      return window.localStorage.getItem(key)
    } catch {
      return null
    }
  },
  set: (key, value) => {
    try {
      window.localStorage.setItem(key, value)
    } catch {
      /* storage unavailable: carry on without saving */
    }
  },
  remove: (key) => {
    try {
      window.localStorage.removeItem(key)
    } catch {
      /* ignore */
    }
  },
}

// Last-loaded data, so revisiting a page shows content instantly while it refreshes in the background.
// Cleared whenever the user changes, so one account never sees another's data.
export const listCache = {
  chats: null,
  drafts: null,
  documents: null,
  cases: null,
  chatDetails: new Map(), // chat id -> { id, title, messages }
  caseDetails: new Map(), // case id -> full Case
}
const clearListCache = () => {
  listCache.chats = null
  listCache.drafts = null
  listCache.documents = null
  listCache.cases = null
  listCache.chatDetails.clear()
  listCache.caseDetails.clear()
  Object.keys(lastRun).forEach((key) => delete lastRun[key]) // allow an immediate re-warm for the next user
  Object.keys(chatRun).forEach((key) => delete chatRun[key])
}

// The token also lives in memory, so login still works for this visit if storage is blocked.
let memoryToken = null
export const tokenStore = {
  get: () => memoryToken ?? storage.get(TOKEN_KEY),
  set: (token) => {
    clearListCache()
    memoryToken = token
    storage.set(TOKEN_KEY, token)
  },
  clear: () => {
    clearListCache()
    memoryToken = null
    storage.remove(TOKEN_KEY)
  },
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}
// AppProvider registers this so any 401 on a protected call logs the user out.
let onUnauthorized = null
export const setUnauthorizedHandler = (fn) => {
  onUnauthorized = fn
}
// FastAPI returns {detail: "text"} or {detail: [{msg, loc}, ...]} for validation errors
const readError = async (res) => {
  try {
    const body = await res.json()
    if (typeof body.detail === "string") return body.detail
    if (Array.isArray(body.detail) && body.detail[0]?.msg)
      return String(body.detail[0].msg).replace(/^Value error, /, "")
  } catch {
    /* not JSON */
  }
  return `Request failed (${res.status})`
}
// Friendly text for the statuses the case engine can return. Pages with translations use
// caseErrorText() below; this is the fallback for code that has no access to them.
const TOO_MANY = "Too many requests. Please try again later."

async function request(path, opts = {}) {
  const { method = "GET", body, auth = true } = opts
  const headers = {}
  if (body !== undefined) headers["Content-Type"] = "application/json"
  const token = tokenStore.get()
  if (auth && token) headers.Authorization = `Bearer ${token}`
  let res
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError(
      0,
      "Cannot reach the server. Check your internet connection or that the backend is running.",
    )
  }
  if (res.status === 401 && auth && onUnauthorized) onUnauthorized()
  if (!res.ok)
    throw new ApiError(
      res.status,
      res.status === 429 ? TOO_MANY : await readError(res),
    )
  if (res.status === 204) return undefined
  return await res.json()
}


// XHR (not fetch) so we can report real upload progress. Used for documents and case evidence.
function uploadFile(path, file, filename, onProgress) {
  return new Promise((resolve, reject) => {
    const form = new FormData()
    form.append("file", file, filename)
    const xhr = new XMLHttpRequest()
    xhr.open("POST", `${API_URL}${path}`)
    const token = tokenStore.get()
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`)
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress((e.loaded / e.total) * 100)
    }
    xhr.onerror = () =>
      reject(new ApiError(0, "Cannot reach the server. Is the backend running?"))
    xhr.onload = () => {
      let body = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        /* ignore */
      }
      if (xhr.status === 401 && onUnauthorized) onUnauthorized()
      if (xhr.status >= 200 && xhr.status < 300) resolve(body)
      else
        reject(
          new ApiError(
            xhr.status,
            xhr.status === 429
              ? TOO_MANY
              : typeof body?.detail === "string"
                ? body.detail
                : `Upload failed (${xhr.status})`,
          ),
        )
    }
    xhr.send(form)
  })
}

// Downloads a protected file (the Authorization header cannot go in an <img src>) and returns a
// blob: URL. The caller must URL.revokeObjectURL() it when finished.
async function fetchBlobUrl(path) {
  const token = tokenStore.get()
  let res
  try {
    res = await fetch(`${API_URL}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
  } catch {
    throw new ApiError(0, "Cannot reach the server.")
  }
  if (res.status === 401 && onUnauthorized) onUnauthorized()
  if (!res.ok) throw new ApiError(res.status, `Request failed (${res.status})`)
  return URL.createObjectURL(await res.blob())
}

// Turns an ApiError into text in the user's language.
// `t` is the translation object (useApp().t).
export const caseErrorText = (e, t) => {
  if (e instanceof ApiError) {
    if (e.status === 429) return t.cases.tooMany
    if (e.status === 502) return t.cases.aiDown
    if (e.status === 503) return t.cases.aiNotSetUp
    if (e.status === 404) return t.cases.notFound
    if (e.status === 0) return e.message
    return e.message
  }
  return t.cases.genericError
}

export const api = {
  // ----- auth -----
  signup: (name, email, password) =>
    request("/auth/signup", {
      method: "POST",
      body: { name, email, password },
      auth: false,
    }),
  login: (email, password) =>
    request("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    }),
  me: () => request("/auth/me"),
  // ----- profile -----
  updateProfile: (name) =>
    request("/auth/me", { method: "PATCH", body: { name } }),
  changePassword: (current_password, new_password) =>
    request("/auth/change-password", {
      method: "POST",
      body: { current_password, new_password },
    }),
  getStats: () => request("/auth/me/stats"),
  exportData: () => request("/auth/me/export"),
  deleteAccount: (password) =>
    request("/auth/me", { method: "DELETE", body: { password } }),
  // ----- chat -----
  ask: (question, chat_id) =>
    request("/chat/ask", {
      method: "POST",
      body: { question, chat_id },
    }),
  listChats: () => request("/chats"),
  getChat: (id) => request(`/chats/${id}`),
  renameChat: (id, title) =>
    request(`/chats/${id}`, { method: "PATCH", body: { title } }),
  deleteChat: (id) => request(`/chats/${id}`, { method: "DELETE" }),
  // ----- documents -----
  listDocuments: () => request("/documents"),
  getDocument: (id) => request(`/documents/${id}`),
  deleteDocument: (id) => request(`/documents/${id}`, { method: "DELETE" }),
  // XHR (not fetch) so we can report real upload progress
  uploadDocument: (file, filename, onProgress) =>
    uploadFile("/documents/upload", file, filename, onProgress),
  // ----- cases (the case engine) -----
  createCase: (problem, language) =>
    request("/cases", { method: "POST", body: { problem, language } }),
  listCases: () => request("/cases"),
  getCase: (id) => request(`/cases/${id}`),
  deleteCase: (id) => request(`/cases/${id}`, { method: "DELETE" }),
  answerQuestions: (id, answers) =>
    request(`/cases/${id}/answers`, { method: "POST", body: { answers } }),
  uploadEvidence: (caseId, file, onProgress) =>
    uploadFile(`/cases/${caseId}/evidence`, file, file.name, onProgress),
  patchEvidence: (caseId, evidenceId, extracted) =>
    request(`/cases/${caseId}/evidence/${evidenceId}`, {
      method: "PATCH",
      body: { extracted },
    }),
  deleteEvidence: (caseId, evidenceId) =>
    request(`/cases/${caseId}/evidence/${evidenceId}`, { method: "DELETE" }),
  fetchEvidenceFile: (caseId, evidenceId) =>
    fetchBlobUrl(`/cases/${caseId}/evidence/${evidenceId}/file`),
  // Can take 10 to 30 seconds: the caller shows a staged progress line
  analyzeCase: (id) => request(`/cases/${id}/analyze`, { method: "POST" }),
  listTemplates: (language = "en") =>
    request(`/templates?language=${language === "hi" ? "hi" : "en"}`),
  createDraftFromCase: (id, template_id, overrides) =>
    request(`/cases/${id}/draft`, {
      method: "POST",
      body: overrides && Object.keys(overrides).length
        ? { template_id, overrides }
        : { template_id },
    }),
  getFilingGuide: (id) => request(`/cases/${id}/filing-guide`),
  // ----- lawyers and free legal help -----
  // `ui` is the language of the labels; `language` in the filters is the language the lawyer speaks
  listLawyers: (params = {}, ui = "en") => {
    const query = new URLSearchParams(
      Object.entries({ ...params, ui: ui === "hi" ? "hi" : "en" }).filter(
        ([, v]) => v !== "" && v !== null && v !== undefined,
      ),
    )
    return request(`/lawyers?${query}`)
  },
  lawyerOptions: (ui = "en") => request(`/lawyers/options?ui=${ui === "hi" ? "hi" : "en"}`),
  legalAid: (ui = "en") => request(`/legal-aid?ui=${ui === "hi" ? "hi" : "en"}`),
  // ----- drafts -----
  listDrafts: () => request("/drafts"),
  getDraft: (id) => request(`/drafts/${id}`),
  generateDraft: (draft_type, details) =>
    request("/drafts/generate", {
      method: "POST",
      body: { draft_type, details },
    }),
  updateDraft: (id, patch) =>
    request(`/drafts/${id}`, { method: "PUT", body: patch }),
  deleteDraft: (id) => request(`/drafts/${id}`, { method: "DELETE" }),
}
// Small valid PDF used by the "Use sample document" button
export const makeSamplePdf = () => {
  const lines = [
    "SAMPLE RENTAL AGREEMENT",
    "1. Rent is Rs 15,000 per month, payable by the 5th.",
    "2. Security deposit of Rs 45,000 is non-refundable.",
    "3. Landlord may terminate this agreement without notice.",
  ]
  const stream =
    "BT /F1 12 Tf 50 750 Td 18 TL " +
    lines.map((l) => `(${l.replace(/[()\\]/g, "")}) Tj T*`).join(" ") +
    " ET"
  const objs = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ]
  let pdf = "%PDF-1.4\n"
  const offsets = []
  objs.forEach((o, i) => {
    offsets.push(pdf.length)
    pdf += `${i + 1} 0 obj\n${o}\nendobj\n`
  })
  const xref = pdf.length
  pdf += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`
  offsets.forEach((o) => (pdf += `${String(o).padStart(10, "0")} 00000 n \n`))
  pdf += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF`
  return new Blob([pdf], { type: "application/pdf" })
}

// Warms the caches in the background (after login, and when the pointer is over a menu link),
// so the next page opens instantly. Results are dropped if the user changed in the meantime.
const lastRun = {}
const warm = (key, load, apply) => {
  const now = Date.now()
  if (now - (lastRun[key] || 0) < 4000) return
  lastRun[key] = now
  const token = tokenStore.get()
  if (!token) return
  load()
    .then((data) => {
      if (tokenStore.get() === token) apply(data)
    })
    .catch(() => {})
}

// Loads one chat's messages in the background (e.g. while the pointer is over it in the sidebar)
const chatRun = {}
const warmChat = (id) => {
  if (listCache.chatDetails.has(id)) return
  const now = Date.now()
  if (now - (chatRun[id] || 0) < 4000) return
  chatRun[id] = now
  const token = tokenStore.get()
  if (!token) return
  api
    .getChat(id)
    .then((c) => {
      // never overwrite fresher data, and never write after the user changed
      if (tokenStore.get() === token && !listCache.chatDetails.has(id))
        listCache.chatDetails.set(id, {
          id: c.id,
          title: c.title,
          messages: c.messages,
        })
    })
    .catch(() => {})
}

export const prefetch = {
  chat: warmChat,
  chats: () =>
    warm("chats", api.listChats, (list) => {
      listCache.chats = list
      list.slice(0, 3).forEach((chat) => warmChat(chat.id)) // the most recent chats open instantly
    }),
  drafts: () => warm("drafts", api.listDrafts, (d) => (listCache.drafts = d)),
  documents: () =>
    warm("documents", api.listDocuments, (d) => (listCache.documents = d)),
  cases: () => warm("cases", api.listCases, (d) => (listCache.cases = d)),
  all: () => {
    prefetch.chats()
    prefetch.cases()
    prefetch.drafts()
    prefetch.documents()
  },
}
