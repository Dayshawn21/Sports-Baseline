import { describe, expect, it, vi } from 'vitest'
import { preloadChunk } from '~/utils/preloadChunk'

describe('preloadChunk', () => {
  it('starts the import once', async () => {
    const load = vi.fn(async () => ({ default: null }))
    await preloadChunk(load)
    expect(load).toHaveBeenCalledTimes(1)
  })

  it('settles quietly when the chunk is missing', async () => {
    await expect(preloadChunk(() => Promise.reject(new TypeError('Failed to fetch')))).resolves.toBeUndefined()
  })
})
