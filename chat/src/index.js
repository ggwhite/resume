// Worker entry. Only the default export lives here: the Workers runtime treats every named export
// of the main module as an entrypoint, so the helpers (and the tests' imports) live in chat.js.
import { handle } from './chat.js'

export default { fetch: (request, env) => handle(request, env) }
