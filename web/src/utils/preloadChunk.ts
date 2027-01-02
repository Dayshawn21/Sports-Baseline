/** Starts a chunk early. A failure is dropped here because opening the panel imports it again and shows the error. */
export async function preloadChunk(load: () => Promise<unknown>): Promise<void> {
  await load().catch(() => undefined)
}
