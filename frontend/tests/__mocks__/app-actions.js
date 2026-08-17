/** Jest stand-in for Vite `app/actions.ts` (uses `import.meta.env`). */
const handler = {
  get(_target, prop) {
    if (prop === "__esModule") return true
    if (!_target[prop]) _target[prop] = jest.fn()
    return _target[prop]
  },
}

module.exports = new Proxy({}, handler)
