export default function Logo() {
  return (
    <span className="logo">
      <img src="/icon.svg" alt="" width="26" height="26" />
      Zuri
    </span>
  )
}

/** Two voices, one rising and one falling. The same mark is on the website button. */
export function Voices() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M4 11V8M9 11V4M14.5 13v6M19.5 13v3" />
    </svg>
  )
}
