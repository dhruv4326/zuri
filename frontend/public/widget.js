// Zuri's call button. Paste this on a website:
// <script src="https://ZURI/widget.js" data-agent="AGENT_ID" async></script>
;(() => {
  const script = document.currentScript
  const agent = script?.dataset.agent
  if (!agent) return console.error('Zuri: the script needs a data-agent attribute.')
  const zuri = new URL(script.src).origin
  const LABEL = { en: 'Talk to us', hi: 'हमसे बात करें' }
  const TITLE = { en: 'Call window', hi: 'कॉल विंडो' }

  async function start() {
    const response = await fetch(`${zuri}/api/website/${agent}`)
    if (!response.ok) throw new Error((await response.json()).detail)
    const { language, button_color } = await response.json()

    // The shadow root keeps the website's styles out of the button, and ours out of the website.
    const host = document.createElement('zuri-call')
    const root = host.attachShadow({ mode: 'closed' })
    const style = new CSSStyleSheet() // unlike a <style> tag, allowed on sites with a strict security policy
    style.replaceSync(`
      :host { all: initial; position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; }
      button {
        display: flex; align-items: center; gap: 11px; height: 54px; padding: 0 24px 0 20px; border: 0; border-radius: 27px;
        color: #fff; font: 600 16px/1 system-ui, sans-serif; cursor: pointer; box-shadow: 0 6px 20px rgb(20 33 29 / 0.22);
      }
      button:hover { filter: brightness(1.12); }
      button:focus-visible { outline: 3px solid #fff; box-shadow: 0 0 0 6px #14211d; }
      svg { width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 2.6; stroke-linecap: round; }
      iframe {
        display: block; width: 360px; height: min(560px, calc(100vh - 40px)); border: 0; border-radius: 18px; background: #fff;
        color-scheme: light; box-shadow: 0 0 0 1px rgb(20 33 29 / 0.08), 0 18px 50px rgb(20 33 29 / 0.22);
      }
      [hidden] { display: none; }
      @media (max-width: 480px) {
        :host(.open) { right: 0; bottom: 0; left: 0; }
        iframe { width: 100%; height: 80vh; height: 80dvh; border-radius: 18px 18px 0 0; }
      }
      @media print { :host { display: none; } }
    `)
    root.adoptedStyleSheets = [style]

    const button = document.createElement('button')
    button.type = 'button'
    button.lang = language
    button.style.background = button_color
    button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 11V8M9 11V4M14.5 13v6M19.5 13v3"/></svg>'
    button.append(LABEL[language])
    root.append(button)
    document.body.append(host)

    let frame
    button.addEventListener('click', () => {
      frame = document.createElement('iframe')
      frame.title = TITLE[language]
      frame.allow = 'microphone; autoplay'
      frame.src = `${zuri}/embed/${agent}`
      button.hidden = true
      host.className = 'open'
      root.append(frame)
      frame.focus()
    })
    addEventListener('message', (event) => {
      if (!frame || event.source !== frame.contentWindow || event.origin !== zuri) return
      if (event.data === 'zuri:ready') frame.contentWindow.postMessage('zuri:hello', zuri)
      if (event.data === 'zuri:close') {
        frame.remove()
        frame = undefined
        host.className = ''
        button.hidden = false
        button.focus()
      }
    })
  }

  const run = () => start().catch((error) => console.warn(`Zuri: ${error.message}`))
  if (document.body) run()
  else addEventListener('DOMContentLoaded', run)
})()
