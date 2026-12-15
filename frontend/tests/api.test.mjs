import assert from 'node:assert/strict'
import test from 'node:test'
import { readFile } from 'node:fs/promises'
import ts from 'typescript'

const source = await readFile(new URL('../src/portal/api.ts', import.meta.url), 'utf8')
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
})
const { api, params, RequestError } = await import('data:text/javascript;base64,' + Buffer.from(outputText).toString('base64'))

test('builds bounded directory requests and includes the authenticated session', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({items: [], total: 100000, page: 2, limit: 25}))
  const listing = await api('/directory/transactions' + params({q: 'ATM withdrawal', page: 2, limit: 25, status: ''}))
  const [url, options] = fetch.mock.calls[0].arguments
  assert.equal(url, '/api/portal/directory/transactions?q=ATM+withdrawal&page=2&limit=25')
  assert.equal(options.credentials, 'include')
  assert.equal(listing.total, 100000)
  assert.deepEqual(listing.items, [])
})

test('submits the versioned human review and propagates a revision conflict', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json({detail: 'Review requires the current draft revision.'}, {status: 409}))
  const path = '/investigations/case/review'
  const review = {version: 1, disposition: 'reviewed', notes: 'Reviewed by an analyst'}
  await assert.rejects(api(path, review), error => error instanceof RequestError && error.status === 409)
  const [url, options] = fetch.mock.calls[0].arguments
  assert.equal(url, '/api/portal' + path)
  assert.equal(options.method, 'POST')
  assert.equal(options.credentials, 'include')
  assert.deepEqual(JSON.parse(options.body), review)
})
