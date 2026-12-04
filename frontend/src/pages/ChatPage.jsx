import {
  ArrowDown,
  Edit3,
  Mic,
  MoreHorizontal,
  Plus,
  Search,
  Send,
  Trash2,
  X,
} from "lucide-react"
import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { useLocation, useNavigate, useSearchParams } from "react-router"
import { useApp } from "../components/AppProvider"
import { CitationPanel } from "../components/Citation"
import { Mascot } from "../components/Mascot"
import {
  freshMessages,
  MessageBubble,
  TypingBubble,
} from "../components/MessageBubble"
import { ConfirmDialog } from "../components/ModuleComponents"
import { TextThree } from "../components/ui/text-three"
import { api, listCache, prefetch } from "../lib/api"
import { useReadAloud, useVoiceInput } from "../lib/speech"

// Same rule as the backend, so the title looks identical before and after the server answers
const makeTitle = (text) => {
  const q = text.split(/\s+/).filter(Boolean).join(" ")
  return q.length <= 60 ? q : `${q.slice(0, 57)}...`
}

export function ChatPage() {
  const { t, lang, user, showToast } = useApp()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const activeId = Number(params.get("id")) || null
  const active = activeId !== null
  // "new" for the empty chat, otherwise the chat id: identifies which chat on screen a request belongs to
  const viewKey = activeId ?? "new"
  const viewRef = useRef(viewKey)
  viewRef.current = viewKey

  const [chats, setChats] = useState(listCache.chats ?? [])
  const [messages, setMessages] = useState(
    () => listCache.chatDetails.get(activeId)?.messages ?? [],
  )
  const [title, setTitle] = useState(
    () => listCache.chatDetails.get(activeId)?.title ?? "",
  )
  const [question, setQuestion] = useState("")
  // Voice: speak a question (the words land in the box and the person presses send), and hear answers read aloud
  const voiceBase = useRef("")
  const read = useReadAloud(lang)
  const voice = useVoiceInput({
    lang,
    onText: (heard) =>
      setQuestion(`${voiceBase.current} ${heard}`.trim().slice(0, 2000)),
    onProblem: (code) => {
      if (code === "not-allowed" || code === "service-not-allowed") showToast(t.voice.micDenied)
      else if (code === "no-speech") showToast(t.voice.noSpeech)
      else if (code !== "aborted") showToast(t.voice.failed)
    },
  })
  const toggleVoice = () => {
    if (voice.listening) return voice.stop()
    read.stop()
    voiceBase.current = question
    voice.start()
  }
  const [waitingKey, setWaitingKey] = useState(null) // chat view with a question in flight
  const [failedKey, setFailedKey] = useState(null)
  const [citation, setCitation] = useState(null)
  const [editing, setEditing] = useState(null)
  const [menu, setMenu] = useState(null)
  const [deleteId, setDeleteId] = useState(null)
  const [showJump, setShowJump] = useState(false)
  const bottomRef = useRef(null)
  const composerRef = useRef(null)
  const cancelRename = useRef(false)
  const instantScroll = useRef(false)
  // id of the chat whose messages are in state (so we do not refetch right after sending)
  const loadedId = useRef(null)
  // a question only blocks / animates the chat it was asked in, not the others
  const waiting = waitingKey === viewKey
  const failed = failedKey === viewKey

  const refreshChats = () =>
    api
      .listChats()
      .then((list) => {
        listCache.chats = list
        setChats(list)
        list.slice(0, 3).forEach((chat) => prefetch.chat(chat.id))
      })
      .catch((e) => showToast(e.message))
  useEffect(() => {
    refreshChats()
  }, [])

  // Show a chat as soon as it is selected (instantly from memory if we have it), then refresh it.
  // Runs before the browser paints, so the previous chat never flashes on screen.
  useLayoutEffect(() => {
    if (activeId === null) {
      loadedId.current = null
      setMessages([])
      setTitle("")
      return
    }
    if (loadedId.current === activeId) return
    const cached = listCache.chatDetails.get(activeId)
    instantScroll.current = true
    setMessages(cached?.messages ?? [])
    setTitle(cached?.title ?? "")
    let cancelled = false
    api
      .getChat(activeId)
      .then((c) => {
        if (cancelled) return
        loadedId.current = c.id
        instantScroll.current = true
        setMessages(c.messages)
        setTitle(c.title)
      })
      .catch((e) => {
        if (cancelled) return
        // only a missing chat sends you back; a network error keeps what is on screen
        showToast(e.status === 404 ? t.chat.notFound : e.message)
        if (e.status === 404) {
          listCache.chatDetails.delete(activeId)
          setParams({}, { replace: true })
        }
      })
    return () => {
      cancelled = true
    }
  }, [activeId])

  // Keep the heading in step with the sidebar title (e.g. after a rename)
  useEffect(() => {
    const entry = chats.find((c) => c.id === activeId)
    if (entry && loadedId.current === activeId) setTitle(entry.title)
  }, [chats, activeId])

  // Remember the open chat so coming back to it is instant
  useEffect(() => {
    if (activeId && loadedId.current === activeId && messages.length > 0) {
      listCache.chatDetails.set(activeId, {
        id: activeId,
        title,
        messages: messages.filter((m) => m.id > 0),
      })
    }
  }, [messages, title, activeId])

  // Scroll to the newest message: instantly when a chat opens, smoothly for new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: instantScroll.current ? "instant" : "smooth",
    })
    instantScroll.current = false
  }, [messages.length, waiting])

  // Close the "..." menu when clicking anywhere else, or pressing Escape
  useEffect(() => {
    if (menu === null) return
    const close = (e) => {
      if (!e.target.closest?.(".history-menu, .history-more")) setMenu(null)
    }
    const esc = (e) => e.key === "Escape" && setMenu(null)
    document.addEventListener("pointerdown", close)
    document.addEventListener("keydown", esc)
    return () => {
      document.removeEventListener("pointerdown", close)
      document.removeEventListener("keydown", esc)
    }
  }, [menu])

  // Put the cursor in the message box (not on touch screens, where it would pop the keyboard open)
  useEffect(() => {
    if (window.matchMedia?.("(pointer: fine)").matches)
      composerRef.current?.focus()
  }, [viewKey])

  const choose = (id) => {
    if (id === activeId) return
    read.stop()
    setParams({ id: String(id) })
    setFailedKey(null)
  }
  const newChat = () => {
    setParams({})
    setQuestion("")
    setFailedKey(null)
  }

  const ask = async (text, optimistic) => {
    const sentFrom = viewKey
    const chatId = activeId
    if (optimistic) {
      const temp = {
        id: -Date.now(),
        role: "user",
        text,
        citations: [],
        created_at: new Date().toISOString(),
      }
      setMessages((m) => [...m, temp])
      if (!active) setTitle(makeTitle(text))
    }
    setWaitingKey(sentFrom)
    setFailedKey(null)
    try {
      const res = await api.ask(text, chatId)
      if (viewRef.current === sentFrom) {
        freshMessages.add(res.assistant_message.id)
        loadedId.current = res.chat_id
        // swap the temporary user message for the saved one and add the answer
        setMessages((m) => [
          ...m.filter((x) => x.id > 0),
          res.user_message,
          res.assistant_message,
        ])
        if (chatId === null)
          setParams({ id: String(res.chat_id) }, { replace: true })
      } else {
        // you opened a different chat while waiting: do not drop the answer into it
        listCache.chatDetails.delete(res.chat_id)
        showToast(t.chat.answerSaved)
      }
      refreshChats()
    } catch (e) {
      if (viewRef.current === sentFrom) setFailedKey(sentFrom)
      showToast(e instanceof Error ? e.message : t.chat.failed)
    } finally {
      setWaitingKey((key) => (key === sentFrom ? null : key))
    }
  }
  const send = (text = question) => {
    const clean = text.trim()
    if (clean.length < 3 || clean.length > 2000 || waiting) return
    setQuestion("")
    ask(clean, true)
  }
  const submit = (e) => {
    e.preventDefault()
    voice.stop()
    send()
  }
  // A question typed into the floating "Ask Billu" box arrives here and is sent once
  const autoAsked = useRef(false)
  useEffect(() => {
    const first = location.state?.ask
    if (!first || autoAsked.current) return
    autoAsked.current = true
    navigate(`${location.pathname}${location.search}`, { replace: true, state: null })
    send(String(first))
  }, [])
  const retry = () => {
    const last = [...messages].reverse().find((m) => m.role === "user")
    if (last) ask(last.text, false)
  }
  const rename = async (chat, value) => {
    setEditing(null)
    if (cancelRename.current) {
      cancelRename.current = false
      return
    }
    const next = value.trim()
    if (!next || next === chat.title) return
    try {
      const updated = await api.renameChat(chat.id, next)
      setChats((all) => {
        const list = all.map((c) => (c.id === chat.id ? updated : c))
        listCache.chats = list
        return list
      })
      const cached = listCache.chatDetails.get(chat.id)
      if (cached)
        listCache.chatDetails.set(chat.id, { ...cached, title: updated.title })
      if (chat.id === activeId) setTitle(updated.title)
    } catch (e) {
      showToast(e instanceof Error ? e.message : t.chat.renameFailed)
    }
  }
  const remove = async () => {
    if (deleteId === null) return
    const id = deleteId
    setDeleteId(null)
    try {
      await api.deleteChat(id)
      listCache.chatDetails.delete(id)
      setChats((all) => {
        const list = all.filter((c) => c.id !== id)
        listCache.chats = list
        return list
      })
      if (activeId === id) newChat()
    } catch (e) {
      showToast(e instanceof Error ? e.message : t.chat.deleteFailed)
    }
  }
  // group history by last activity
  const startOfDay = (d) =>
    new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const todayStart = startOfDay(new Date())
  const dayMs = 86_400_000
  const when = (c) => startOfDay(new Date(c.updated_at))
  // Search box above the chat history
  const [historyFilter, setHistoryFilter] = useState("")

  const needle = historyFilter.trim().toLowerCase()
  const visibleChats = needle
    ? chats.filter((c) => c.title.toLowerCase().includes(needle))
    : chats
  const groups = [
    {
      name: t.chat.today,
      items: visibleChats.filter((c) => when(c) >= todayStart),
    },
    {
      name: t.chat.yesterday,
      items: visibleChats.filter(
        (c) => when(c) < todayStart && when(c) >= todayStart - dayMs,
      ),
    },
    {
      name: t.chat.earlier,
      items: visibleChats.filter((c) => when(c) < todayStart - dayMs),
    },
  ]
  return (
    <div className="chat-layout fade-rise">
      <aside className="history-panel">
        <button className="button new-chat" onClick={newChat}>
          <Plus size={17} />
          {t.chat.new}
        </button>
        {chats.length >= 4 && (
          <div className="history-search">
            <Search size={14} />
            <input
              value={historyFilter}
              onChange={(e) => setHistoryFilter(e.target.value)}
              placeholder={t.chat.searchChats}
              aria-label={t.chat.searchChats}
            />
            {historyFilter && (
              <button
                type="button"
                onClick={() => setHistoryFilter("")}
                aria-label={t.profile.cancel}
              >
                <X size={13} />
              </button>
            )}
          </div>
        )}
        <div className="history-scroll">
          {needle && visibleChats.length === 0 && (
            <p className="history-empty">{t.chat.noMatches}</p>
          )}
          {groups.map(
            (group) =>
              group.items.length > 0 && (
                <section key={group.name}>
                  <h3>{group.name}</h3>
                  {group.items.map((chat) => (
                    <div
                      className={`history-item ${chat.id === activeId ? "active" : ""}`}
                      key={chat.id}
                    >
                      {editing === chat.id ? (
                        <input
                          autoFocus
                          defaultValue={chat.title}
                          onBlur={(e) => rename(chat, e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") e.currentTarget.blur()
                            if (e.key === "Escape") {
                              cancelRename.current = true
                              e.currentTarget.blur()
                            }
                          }}
                        />
                      ) : (
                        <button
                          className="history-title"
                          onClick={() => choose(chat.id)}
                          onMouseEnter={() => prefetch.chat(chat.id)}
                          onFocus={() => prefetch.chat(chat.id)}
                        >
                          {chat.title}
                        </button>
                      )}
                      <button
                        className="history-more"
                        aria-label={t.chat.actions}
                        onClick={() =>
                          setMenu(menu === chat.id ? null : chat.id)
                        }
                      >
                        <MoreHorizontal size={17} />
                      </button>
                      {menu === chat.id && (
                        <div className="history-menu">
                          <button
                            onClick={() => {
                              setEditing(chat.id)
                              setMenu(null)
                            }}
                          >
                            <Edit3 size={14} />
                            {t.chat.rename}
                          </button>
                          <button
                            className="danger"
                            onClick={() => {
                              setDeleteId(chat.id)
                              setMenu(null)
                            }}
                          >
                            <Trash2 size={14} />
                            {t.chat.delete}
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </section>
              ),
          )}
        </div>
      </aside>
      <section className="conversation">
        {!active && messages.length === 0 ? (
          <div className="chat-empty">
            <div className="chat-mascot">
              <Mascot mood="wave" size={150} />
              <p className="billu-bubble">{t.mascot.hello}</p>
            </div>
            <span className="eyebrow">{t.chat.eyebrow}</span>
            <h1>
              <TextThree
                text={t.chat.greeting.replace(
                  "{name}",
                  user?.name?.trim().split(/\s+/)[0] ?? "",
                )}
              />
            </h1>
            <p>{t.chat.prompt}</p>
            <div className="starters">
              {t.chat.starters.map((item, i) => (
                <button key={item} onClick={() => send(item)}>
                  <span>0{i + 1}</span>
                  {item}
                </button>
              ))}
            </div>
            <p className="billu-note">{t.mascot.note}</p>
          </div>
        ) : (
          <div
            className="messages"
            onScroll={(e) => {
              const el = e.currentTarget
              setShowJump(
                el.scrollHeight - el.scrollTop - el.clientHeight > 240,
              )
            }}
          >
            <div className="conversation-title">
              <span className="eyebrow">{t.chat.conversation}</span>
              <h1>{title}</h1>
            </div>
            {messages.map((message, index) => (
              <MessageBubble
                key={message.id}
                message={message}
                onCitation={setCitation}
                read={read}
                question={
                  message.role === "assistant"
                    ? messages.slice(0, index).reverse().find((m) => m.role === "user")?.text
                    : undefined
                }
              />
            ))}
            {waiting && <TypingBubble />}
            {failed && messages.length > 0 && (
              <MessageBubble
                message={messages.at(-1)}
                onCitation={setCitation}
                failed
                onRetry={retry}
              />
            )}
            <div ref={bottomRef} />
          </div>
        )}
        {showJump && (
          <button
            className="scroll-bottom"
            aria-label={t.chat.scrollBottom}
            onClick={() =>
              bottomRef.current?.scrollIntoView({ behavior: "smooth" })
            }
          >
            <ArrowDown size={17} />
          </button>
        )}
        <form className="composer" onSubmit={submit}>
          <textarea
            ref={composerRef}
            value={question}
            onChange={(e) => setQuestion(e.target.value.slice(0, 2000))}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                send()
              }
            }}
            placeholder={t.chat.placeholder}
            aria-label={t.chat.placeholder}
          />
          <div className="composer-foot">
            <span className={question.length > 1900 ? "danger-text" : ""}>
              {voice.listening ? t.voice.listening : `${question.length} / 2000 ${t.chat.chars}`}
            </span>
            {voice.supported && (
              <button
                type="button"
                className={`mic-button ${voice.listening ? "on" : ""}`}
                onClick={toggleVoice}
                aria-pressed={voice.listening}
                aria-label={voice.listening ? t.voice.stop : t.voice.speak}
                title={voice.listening ? t.voice.stop : t.voice.speak}
              >
                <Mic size={17} />
              </button>
            )}
            <button
              className="send-button"
              disabled={question.trim().length < 3 || waiting}
              aria-label={t.chat.send}
            >
              <Send size={18} />
            </button>
          </div>
        </form>
      </section>
      <CitationPanel citation={citation} onClose={() => setCitation(null)} />
      {deleteId && (
        <ConfirmDialog
          title={t.chat.deleteTitle}
          body={t.chat.deleteBody}
          cancel={t.chat.cancel}
          confirm={t.chat.confirm}
          onCancel={() => setDeleteId(null)}
          onConfirm={remove}
        />
      )}
    </div>
  )
}
