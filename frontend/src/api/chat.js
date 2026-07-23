const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(
  /\/$/,
  "",
);
const CHAT_ENDPOINT = `${API_BASE_URL}/api/v1/chat`;
const REQUEST_TIMEOUT_MS = 65_000;

export class ChatApiError extends Error {
  constructor(message, { status = null, code = "chat_request_failed" } = {}) {
    super(message);
    this.name = "ChatApiError";
    this.status = status;
    this.code = code;
  }
}

function getValidationMessage(detail) {
  if (!Array.isArray(detail)) {
    return null;
  }

  const messages = detail
    .map((item) => item?.msg)
    .filter((message) => typeof message === "string");

  return messages.length > 0 ? messages.join(" ") : null;
}

function getErrorDetails(payload, status) {
  const appError = payload?.error;
  if (typeof appError?.message === "string") {
    return {
      message: appError.message,
      code: appError.code ?? "chat_request_failed",
    };
  }

  if (typeof payload?.detail === "string") {
    return {
      message: payload.detail,
      code: "request_validation_failed",
    };
  }

  const validationMessage = getValidationMessage(payload?.detail);
  if (validationMessage) {
    return {
      message: validationMessage,
      code: "request_validation_failed",
    };
  }

  return {
    message: `The chat request failed with status ${status}.`,
    code: "chat_request_failed",
  };
}

export async function sendChatMessage(message) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(
    () => controller.abort(),
    REQUEST_TIMEOUT_MS,
  );

  try {
    const response = await fetch(CHAT_ENDPOINT, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ message }),
      signal: controller.signal,
    });

    const payload = await response.json().catch(() => null);

    if (!response.ok) {
      const details = getErrorDetails(payload, response.status);
      throw new ChatApiError(details.message, {
        status: response.status,
        code: details.code,
      });
    }

    if (typeof payload?.answer !== "string" || !payload.answer.trim()) {
      throw new ChatApiError("The backend returned an invalid chat response.", {
        status: response.status,
        code: "invalid_chat_response",
      });
    }

    return payload.answer;
  } catch (error) {
    if (error instanceof ChatApiError) {
      throw error;
    }

    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ChatApiError(
        "The chat request timed out. Please try again.",
        { code: "chat_request_timeout" },
      );
    }

    throw new ChatApiError(
      "Unable to reach the backend. Confirm that the API is running and try again.",
      { code: "chat_network_error" },
    );
  } finally {
    window.clearTimeout(timeoutId);
  }
}
