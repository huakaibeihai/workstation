import { useState } from "react";

import { sendChatMessage } from "./api/chat.js";
import ChatForm from "./components/ChatForm.jsx";
import ChatResult from "./components/ChatResult.jsx";

const INITIAL_STATE = "idle";

export default function App() {
  const [message, setMessage] = useState("");
  const [status, setStatus] = useState(INITIAL_STATE);
  const [lastQuestion, setLastQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();

    if (!message.trim()) {
      setErrorMessage("Enter a message before sending the request.");
      setStatus("error");
      return;
    }

    const submittedMessage = message;
    setStatus("loading");
    setAnswer("");
    setErrorMessage("");

    try {
      const responseAnswer = await sendChatMessage(submittedMessage);
      setLastQuestion(submittedMessage.trim());
      setAnswer(responseAnswer);
      setMessage("");
      setStatus("success");
    } catch (error) {
      setErrorMessage(error.message);
      setStatus("error");
    }
  }

  return (
    <main className="app-shell">
      <header className="hero">
        <div>
          <p className="eyebrow">AI Application Engineer Portfolio</p>
          <h1>Enterprise AI Workspace</h1>
          <p className="hero-copy">
            A focused interface for demonstrating the validated FastAPI chat
            contract and DeepSeek provider integration.
          </p>
        </div>
        <div className="status-badge">
          <span aria-hidden="true" />
          Chat API demo
        </div>
      </header>

      <section className="workspace" aria-label="AI chat workspace">
        <div className="input-card">
          <div className="section-heading">
            <p className="section-number">01</p>
            <div>
              <h2>Test the chat API</h2>
              <p>Submit one message and inspect the backend response.</p>
            </div>
          </div>

          <ChatForm
            message={message}
            isLoading={status === "loading"}
            onMessageChange={setMessage}
            onSubmit={handleSubmit}
          />
        </div>

        <div className="output-panel">
          <div className="section-heading compact-heading">
            <p className="section-number">02</p>
            <div>
              <h2>Response</h2>
              <p>Explicit UI state from the latest request.</p>
            </div>
          </div>

          <ChatResult
            status={status}
            question={lastQuestion}
            answer={answer}
            errorMessage={errorMessage}
          />
        </div>
      </section>

      <footer>
        <span>React</span>
        <span>FastAPI</span>
        <span>DeepSeek</span>
        <span>Testable provider boundary</span>
      </footer>
    </main>
  );
}
