import client from './client'
import type { SoccerMatchDetail, SoccerSlateResponse } from '~/types/soccer'

export async function fetchSoccerSlate(date: string | null): Promise<SoccerSlateResponse> {
  const { data } = await client.get<SoccerSlateResponse>('/soccer/slate', { params: date === null ? {} : { date } })
  return data
}

export async function fetchSoccerMatch(gameId: number): Promise<SoccerMatchDetail> {
  const { data } = await client.get<SoccerMatchDetail>(`/soccer/matches/${gameId}`)
  return data
}
