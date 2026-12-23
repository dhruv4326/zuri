export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function api<T = void>(path: string, method: 'GET' | 'POST' = 'GET'): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, { method })
  } catch {
    throw new ApiError(0, 'Could not reach Zuri. Check your connection and try again.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(response.status, typeof body?.detail === 'string' ? body.detail : 'Zuri is not responding. Try again in a minute.')
  }
  return response.status === 204 ? (undefined as T) : response.json()
}
