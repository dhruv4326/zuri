export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function api<T = void>(path: string, method: 'GET' | 'POST' | 'PUT' | 'DELETE' = 'GET', body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method,
      ...(body !== undefined && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    })
  } catch {
    throw new ApiError(0, 'Could not reach Zuri. Check your connection and try again.')
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    throw new ApiError(
      response.status,
      typeof detail === 'string'
        ? detail
        : response.status === 422
          ? 'Some details are missing or too long. Check the form and try again.'
          : 'Zuri is not responding. Try again in a minute.',
    )
  }
  return response.status === 204 ? (undefined as T) : response.json()
}
