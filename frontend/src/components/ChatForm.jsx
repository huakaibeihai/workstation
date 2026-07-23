export default function ChatForm({
  message,
  isLoading,
  onMessageChange,
  onSubmit,
}) {
  const canSubmit = message.trim().length > 0 && !isLoading;

  return (
    <form className="chat-form" onSubmit={onSubmit}>
      <div className="field-heading">
        <label htmlFor="chat-message">Your message</label>
        <span className="character-count">{message.length}/4000</span>
      </div>

      <textarea
        id="chat-message"
        name="message"
        rows="6"
        maxLength="4000"
        placeholder="Ask about an engineering concept, architecture decision, or AI workflow..."
        value={message}
        disabled={isLoading}
        onChange={(event) => onMessageChange(event.target.value)}
      />

      <div className="form-actions">
        <p className="form-hint">Responses come from the configured DeepSeek provider.</p>
        <button type="submit" disabled={!canSubmit}>
          {isLoading ? "Sending..." : "Send message"}
        </button>
      </div>
    </form>
  );
}
