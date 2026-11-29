// AI contribution: 50% or more AI-generated
/** The manager's own store profile (US-15), identified by the server-side session. */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import {
  getStoreProfile,
  storeProfileKey,
  StoreProfileFailed,
  type StoreLanguage,
} from "../../../features/stores/profileApi";
import { CURRENT_USER_QUERY_KEY, useCurrentUser } from "../../../shared/auth/currentUser";
import { AppBar, ErrorState, LoadingState } from "../../../shared/ui";
import { StoreProfileForm } from "../components/StoreProfileForm";

function useProfileQuery() {
  const { i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { data: user } = useCurrentUser();
  const language: StoreLanguage = i18n.resolvedLanguage === "en" ? "en" : "fr";
  const queryKey = storeProfileKey(user?.id ?? "", user?.store ?? null);
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) => getStoreProfile(language, signal),
    enabled: user?.role === "store_manager",
    retry: false,
  });
  const mismatched = Boolean(query.data && query.data.id !== user?.store);
  const retry = () => {
    void queryClient.invalidateQueries({ queryKey: CURRENT_USER_QUERY_KEY });
    void query.refetch();
  };
  return { user, language, queryKey, query, mismatched, retry };
}

function ProfileContent({ state }: { state: ReturnType<typeof useProfileQuery> }) {
  const { t } = useTranslation();
  const { query, mismatched, user, queryKey, language, retry } = state;
  const accessError =
    query.error instanceof StoreProfileFailed && [401, 403, 404].includes(query.error.status ?? 0);
  if (query.isPending) return <LoadingState />;
  if (query.data && !mismatched && !accessError) {
    return (
      <StoreProfileForm
        key={`${user?.id}:${query.data.id}`}
        profile={query.data}
        queryKey={queryKey}
        language={language}
      />
    );
  }
  return (
    <ErrorState
      title={accessError || mismatched ? t("store.profile.unavailable") : undefined}
      description={
        mismatched
          ? t("store.profile.sessionChanged")
          : accessError
            ? t("store.profile.accessHelp")
            : undefined
      }
      onRetry={retry}
    />
  );
}

export function StoreProfile() {
  const { t } = useTranslation();
  const state = useProfileQuery();
  return (
    <>
      <AppBar title={t("store.profile.title")} />
      <ProfileContent state={state} />
    </>
  );
}
