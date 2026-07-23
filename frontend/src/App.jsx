import { useEffect, useState } from "react";

import {
  askRag,
  askFileTool,
  chunkFile,
  embedFile,
  listConversations,
  listFiles,
  loadConversation,
  loginUser,
  registerUser,
  uploadFile,
} from "./api/workspace.js";

const EMPTY_AUTH = { email: "", password: "", full_name: "" };

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("access_token"));
  const [authMode, setAuthMode] = useState("login");
  const [auth, setAuth] = useState(EMPTY_AUTH);
  const [files, setFiles] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [citations, setCitations] = useState([]);
  const [toolAnswer, setToolAnswer] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function refreshWorkspace(activeToken = token) {
    const [filePayload, conversationPayload] = await Promise.all([
      listFiles(activeToken),
      listConversations(activeToken),
    ]);
    setFiles(filePayload.items);
    setConversations(conversationPayload.items);
  }

  useEffect(() => {
    if (!token) return;
    refreshWorkspace().catch((requestError) => setError(requestError.message));
  }, [token]);

  async function handleAuth(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setStatus(authMode === "register" ? "正在注册…" : "正在登录…");
    try {
      if (authMode === "register") {
        await registerUser(auth);
      }
      const result = await loginUser({
        email: auth.email,
        password: auth.password,
      });
      localStorage.setItem("access_token", result.access_token);
      setToken(result.access_token);
      setAuth(EMPTY_AUTH);
      setStatus("登录成功。");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setBusy(true);
    setError("");
    try {
      setStatus("1/3 正在上传文件…");
      const storedFile = await uploadFile(token, file);
      setStatus("2/3 正在切片…");
      await chunkFile(token, storedFile.id);
      setStatus("3/3 正在生成向量…");
      await embedFile(token, storedFile.id);
      await refreshWorkspace();
      setStatus(`${storedFile.original_filename} 已完成上传、切片和向量化。`);
    } catch (requestError) {
      setError(requestError.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  }

  async function handleAsk(event) {
    event.preventDefault();
    const submittedQuestion = question.trim();
    if (!submittedQuestion) return;

    setBusy(true);
    setError("");
    setStatus("正在检索文件并生成回答…");
    try {
      const result = await askRag(token, submittedQuestion, conversationId);
      setConversationId(result.conversation_id);
      setCitations(result.citations);
      setQuestion("");
      const history = await loadConversation(token, result.conversation_id);
      setMessages(history.messages);
      await refreshWorkspace();
      setStatus("回答和会话历史已保存。");
    } catch (requestError) {
      setError(requestError.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  }

  async function handleToolDemo() {
    setBusy(true);
    setError("");
    setStatus("模型正在选择并执行 list_user_files tool…");
    try {
      const result = await askFileTool(token);
      setToolAnswer(result.answer);
      setStatus(`Tool Calling 完成：${result.tool.name}`);
    } catch (requestError) {
      setError(requestError.message);
      setStatus("");
    } finally {
      setBusy(false);
    }
  }

  async function selectConversation(id) {
    setBusy(true);
    setError("");
    try {
      const history = await loadConversation(token, id);
      setConversationId(id);
      setMessages(history.messages);
      setCitations([]);
      setStatus(`已载入会话 #${id}。`);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    localStorage.removeItem("access_token");
    setToken(null);
    setFiles([]);
    setConversations([]);
    setMessages([]);
    setConversationId(null);
    setCitations([]);
    setToolAnswer("");
    setStatus("");
    setError("");
  }

  if (!token) {
    return (
      <main className="auth-page">
        <section className="auth-copy">
          <p className="eyebrow">AI Application Engineer Portfolio</p>
          <h1>Enterprise AI Workspace</h1>
          <p>从一份文本文件开始，完成检索、回答、引用和会话历史闭环。</p>
          <ul>
            <li>PostgreSQL + pgvector</li>
            <li>SiliconFlow Embedding</li>
            <li>DeepSeek grounded answer</li>
          </ul>
        </section>
        <form className="auth-card" onSubmit={handleAuth}>
          <div className="mode-switch" aria-label="认证模式">
            <button type="button" className={authMode === "login" ? "active" : ""} onClick={() => setAuthMode("login")}>登录</button>
            <button type="button" className={authMode === "register" ? "active" : ""} onClick={() => setAuthMode("register")}>注册</button>
          </div>
          <h2>{authMode === "login" ? "欢迎回来" : "创建 Demo 账户"}</h2>
          {authMode === "register" && (
            <label>姓名（可选）<input value={auth.full_name} onChange={(event) => setAuth({ ...auth, full_name: event.target.value })} /></label>
          )}
          <label>Email<input type="email" required value={auth.email} onChange={(event) => setAuth({ ...auth, email: event.target.value })} /></label>
          <label>Password<input type="password" required minLength="8" value={auth.password} onChange={(event) => setAuth({ ...auth, password: event.target.value })} /></label>
          {error && <p className="alert error">{error}</p>}
          {status && <p className="alert">{status}</p>}
          <button className="primary" disabled={busy}>{busy ? "请稍候…" : authMode === "login" ? "登录 Workspace" : "注册并登录"}</button>
        </form>
      </main>
    );
  }

  return (
    <main className="dashboard">
      <header>
        <div><p className="eyebrow">RAG Demo Workspace</p><h1>企业知识问答</h1></div>
        <button className="ghost" onClick={logout}>退出登录</button>
      </header>

      {(status || error) && <div className={`banner ${error ? "error" : ""}`}>{error || status}</div>}

      <section className="dashboard-grid">
        <aside className="sidebar">
          <div className="panel">
            <div className="panel-title"><div><span>STEP 1</span><h2>知识文件</h2></div><label className={`upload-button ${busy ? "disabled" : ""}`}>上传 .txt<input type="file" accept=".txt,text/plain" disabled={busy} onChange={handleUpload} /></label></div>
            <div className="list">
              {files.length === 0 ? <p className="empty">尚未上传文件。</p> : files.map((file) => <div className="file-row" key={file.id}><strong>{file.original_filename}</strong><span>{Math.ceil(file.size_bytes / 1024)} KB · 已入库</span></div>)}
            </div>
            <div className="tool-demo">
              <button className="ghost" disabled={busy} onClick={handleToolDemo}>运行 Tool Calling</button>
              {toolAnswer && <p>{toolAnswer}</p>}
            </div>
          </div>

          <div className="panel history-panel">
            <div className="panel-title"><div><span>HISTORY</span><h2>会话历史</h2></div><button className="text-button" onClick={() => { setConversationId(null); setMessages([]); setCitations([]); }}>新会话</button></div>
            <div className="list">
              {conversations.length === 0 ? <p className="empty">完成第一次问答后显示。</p> : conversations.map((item) => <button className={`conversation-row ${conversationId === item.id ? "selected" : ""}`} key={item.id} onClick={() => selectConversation(item.id)}><strong>{item.title}</strong><span>Conversation #{item.id}</span></button>)}
            </div>
          </div>
        </aside>

        <section className="chat-panel">
          <div className="chat-heading"><div><span>STEP 2</span><h2>基于文件提问</h2></div><span className="conversation-chip">{conversationId ? `Conversation #${conversationId}` : "New conversation"}</span></div>
          <div className="messages" aria-live="polite">
            {messages.length === 0 ? <div className="welcome"><div>RAG</div><h2>上传文件，然后提出第一个问题</h2><p>系统会跨文件检索相关 chunk，并在回答下方展示可追溯引用。</p></div> : messages.map((message) => <article key={message.id} className={`message ${message.role}`}><span>{message.role === "user" ? "你" : "AI"}</span><p>{message.content}</p></article>)}
          </div>

          {citations.length > 0 && <section className="citations"><h3>本次回答引用</h3><div className="citation-grid">{citations.map((citation) => <article key={citation.citation_id}><span>[{citation.citation_id}] {citation.filename} · chunk {citation.chunk_index}</span><p>{citation.content}</p><small>score {citation.score.toFixed(3)}</small></article>)}</div></section>}

          <form className="question-form" onSubmit={handleAsk}>
            <textarea aria-label="问题" placeholder={files.length ? "询问上传文件中的内容…" : "请先上传并处理一个 .txt 文件"} value={question} disabled={busy || files.length === 0} onChange={(event) => setQuestion(event.target.value)} />
            <button className="primary" disabled={busy || files.length === 0 || !question.trim()}>{busy ? "处理中…" : "发送问题"}</button>
          </form>
        </section>
      </section>
    </main>
  );
}
