const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function handleResponse(response) {
  const contentType = response.headers.get("content-type") || "";
  const isJson = contentType.includes("application/json");
  const data = isJson ? await response.json() : await response.text();

  if (!response.ok) {
    const message =
      (isJson && (data.message || data.detail || data.error)) ||
      (typeof data === "string" && data) ||
      `Request failed with status ${response.status}`;
    throw new Error(message);
  }
  return data;
}

export async function fetchHealth() {
  const res = await fetch(`${API_BASE}/api/health`);
  return handleResponse(res);
}

export async function generateQuestions({
  inputType,
  topic,
  questionCount,
  difficulty,
  questionFormat,
  additionalComment,
  file,
}) {
  const formData = new FormData();
  formData.append("inputType", inputType);
  if (topic && topic.trim()) {
    formData.append("topic", topic.trim());
  }
  formData.append("questionCount", String(questionCount));
  formData.append("difficulty", difficulty);
  formData.append("questionFormat", questionFormat);
  if (additionalComment && additionalComment.trim()) {
    formData.append("additionalComment", additionalComment.trim());
  }
  if (file) {
    formData.append("file", file);
  }

  const res = await fetch(`${API_BASE}/api/questions/generate`, {
    method: "POST",
    body: formData,
  });
  return handleResponse(res);
}

export async function fetchHistory() {
  const res = await fetch(`${API_BASE}/api/questions/history`);
  return handleResponse(res);
}

export async function fetchGenerationById(id) {
  const res = await fetch(`${API_BASE}/api/questions/${id}`);
  return handleResponse(res);
}

export async function deleteGenerationById(id) {
  const res = await fetch(`${API_BASE}/api/questions/${id}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    return handleResponse(res);
  }
}
