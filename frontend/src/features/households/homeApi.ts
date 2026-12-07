// AI contribution: 50% or more AI-generated
import { skipToken, useQuery } from "@tanstack/react-query";

import type { components } from "../../shared/api/generated";
import { statusTones } from "../../shared/ui/statusTones";

export type HouseholdHomeSummary = components["schemas"]["HouseholdHome"];

export class HouseholdHomeSessionError extends Error {}

const MAX_TIMER_DELAY_MS = 2 ** 31 - 1;

const isRecord = (data: unknown): data is Record<string, unknown> =>
  typeof data === "object" && data !== null && !Array.isArray(data);

function isRefreshDelay(value: unknown): boolean {
  return (
    value === null ||
    (typeof value === "number" &&
      Number.isInteger(value) &&
      value > 0 &&
      value <= MAX_TIMER_DELAY_MS)
  );
}

function isHomeSummary(data: unknown): data is HouseholdHomeSummary {
  if (!isRecord(data)) return false;
  const { status, expires_at, days_left, show_renewal, refresh_after_ms } = data;
  return (
    typeof status === "string" &&
    Object.hasOwn(statusTones.household, status) &&
    typeof show_renewal === "boolean" &&
    isRefreshDelay(refresh_after_ms) &&
    (expires_at === null
      ? days_left === null && !show_renewal && refresh_after_ms === null
      : typeof expires_at === "string" &&
        Number.isFinite(Date.parse(expires_at)) &&
        typeof days_left === "number" &&
        Number.isInteger(days_left) &&
        days_left >= 0)
  );
}

async function fetchHouseholdHome(
  accountId: string,
  signal: AbortSignal,
): Promise<HouseholdHomeSummary | null> {
  const response = await fetch("/api/households/me/", {
    headers: { Accept: "application/json", "X-Account-Id": accountId },
    signal,
  });
  if ([401, 403, 409].includes(response.status)) {
    throw new HouseholdHomeSessionError(`Household file refused: ${response.status}`);
  }
  if (response.status === 404) {
    const error: unknown = await response.json();
    if (isRecord(error) && error.code === "household_not_linked") return null;
  }
  if (!response.ok) throw new Error(`Household file unavailable: ${response.status}`);
  const data: unknown = await response.json();
  if (!isHomeSummary(data)) throw new Error("Invalid household file response");
  return data;
}

export function useHouseholdHome(accountId: string | undefined) {
  return useQuery({
    queryKey: ["households", "home", accountId],
    queryFn: accountId ? ({ signal }) => fetchHouseholdHome(accountId, signal) : skipToken,
    retry: false,
    refetchInterval: ({ state }) =>
      state.status === "success" ? (state.data?.refresh_after_ms ?? false) : false,
  });
}
