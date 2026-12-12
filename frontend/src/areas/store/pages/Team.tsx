// AI contribution: 50% or more AI-generated
/** The authenticated manager's team; stale account metadata never selects a store. */
import { Stack } from "@mantine/core";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import {
  getStoreTeam,
  storeTeamKey,
  StoreTeamFailed,
  type TeamLanguage,
} from "../../../features/stores/teamApi";
import { CURRENT_USER_QUERY_KEY, useCurrentUser } from "../../../shared/auth/currentUser";
import { AppBar, ErrorState, LoadingState } from "../../../shared/ui";
import { TeamInviteForm } from "../components/TeamInviteForm";
import { TeamRoster } from "../components/TeamRoster";

function useTeamQuery() {
  const { i18n } = useTranslation();
  const client = useQueryClient();
  const { data: user } = useCurrentUser();
  const language: TeamLanguage = i18n.resolvedLanguage === "en" ? "en" : "fr";
  const queryKey = storeTeamKey(user?.id ?? "", user?.store ?? null);
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) => getStoreTeam(language, signal),
    enabled: user?.role === "store_manager",
    retry: false,
  });
  const retry = () => {
    void client.invalidateQueries({ queryKey: CURRENT_USER_QUERY_KEY });
    void query.refetch();
  };
  return { user, language, queryKey, query, retry };
}

function TeamContent({ state }: { state: ReturnType<typeof useTeamQuery> }) {
  const { t } = useTranslation();
  const { user, query, queryKey, language, retry } = state;
  const mismatched = Boolean(query.data && query.data.store_id !== user?.store);
  const denied =
    query.error instanceof StoreTeamFailed && [401, 403, 404].includes(query.error.status ?? 0);
  if (query.isPending) return <LoadingState />;
  if (query.data && user && !mismatched && !denied) {
    const expected = { accountId: user.id, storeId: query.data.store_id };
    const options = { expected, queryKey, language };
    return (
      <Stack key={`${user.id}:${query.data.store_id}`} p="md" gap="lg">
        <TeamInviteForm {...options} />
        <TeamRoster {...options} members={query.data.members} />
      </Stack>
    );
  }
  return (
    <ErrorState
      title={denied || mismatched ? t("store.team.unavailable") : undefined}
      description={mismatched ? t("store.team.sessionChanged") : undefined}
      onRetry={retry}
    />
  );
}

export function Team() {
  const { t } = useTranslation();
  const state = useTeamQuery();
  return (
    <>
      <AppBar title={t("store.team.title")} />
      <TeamContent state={state} />
    </>
  );
}
