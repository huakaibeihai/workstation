export default function ChatResult({ status, question, answer, errorMessage }) {
  if (status === "loading") {
    return (
      <section className="result-card state-card" aria-live="polite">
        <div className="loading-indicator" aria-hidden="true" />
        <div>
          <p className="state-title">Generating a response</p>
          <p className="state-copy">The backend is contacting the AI provider.</p>
        </div>
      </section>
    );
  }

  if (status === "error") {
    return (
      <section className="result-card error-card" role="alert">
        <p className="state-label">Request failed</p>
        <h2>Chat is temporarily unavailable</h2>
        <p>{errorMessage}</p>
      </section>
    );
  }

  if (status === "success") {
    return (
      <section className="result-card success-card" aria-live="polite">
        <p className="state-label">Latest response</p>
        <div className="conversation-block question-block">
          <span>You</span>
          <p>{question}</p>
        </div>
        <div className="conversation-block answer-block">
          <span>Assistant</span>
          <p>{answer}</p>
        </div>
      </section>
    );
  }

  return (
    <section className="result-card empty-card">
      <p className="state-label">Ready</p>
      <h2>No conversation yet</h2>
      <p>Send a message to verify the backend chat flow end to end.</p>
    </section>
  );
}
