// AI contribution: 50% or more AI-generated
/** Save only manager-editable changes and retain the draft when the server refuses it. */
import { useForm } from "@mantine/form";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { CURRENT_USER_QUERY_KEY } from "../../shared/auth/currentUser";
import {
  StoreProfileFailed,
  getStoreProfile,
  updateStoreProfile,
  type ManagerStoreProfile,
  type StoreLanguage,
  type StoreProfileQueryKey,
} from "./profileApi";
import {
  profileChanges,
  profileFieldErrors,
  profileModifiedFields,
  profileRules,
  profileValues,
} from "./profileForm";

type Draft = ReturnType<typeof useProfileDraft>;
type Conflict = ReturnType<typeof useProfileConflict>;

interface SaveOptions {
  draft: Draft;
  conflict: Conflict;
  queryKey: StoreProfileQueryKey;
  language: StoreLanguage;
}

function useProfileSave({ draft, conflict, queryKey, language }: SaveOptions) {
  const queryClient = useQueryClient();
  return useMutation({
    onMutate: () => draft.form.values,
    mutationFn: (changes: ReturnType<typeof profileChanges>) =>
      updateStoreProfile(changes, language, {
        accountId: queryKey[1],
        storeId: draft.baseline.id,
        openingHoursVersion: draft.baseline.opening_hours_version,
      }),
    onSuccess: async (updated) => {
      await queryClient.cancelQueries({ queryKey, exact: true });
      const stored = queryClient.setQueryData<ManagerStoreProfile>(queryKey, updated) ?? updated;
      draft.replace(stored, true);
    },
    onError: (error) => {
      draft.form.setErrors(profileFieldErrors(error));
      if (error instanceof StoreProfileFailed && error.status === 409) {
        conflict.refuse(error);
        if (error.code !== "opening_hours_changed") {
          void queryClient.invalidateQueries({ queryKey: CURRENT_USER_QUERY_KEY });
        }
        void queryClient.invalidateQueries({
          queryKey,
          exact: true,
          refetchType: error.code === "opening_hours_changed" ? "none" : "active",
        });
      }
    },
  });
}

function useProfileDraft(profile: ManagerStoreProfile) {
  const [baseline, setBaseline] = useState(profile);
  const [saved, setSaved] = useState(false);
  const [validationAttempt, setValidationAttempt] = useState(0);
  const form = useForm({
    initialValues: profileValues(profile),
    validate: profileRules(),
    onValuesChange: () => setSaved(false),
  });
  const replace = (updated: ManagerStoreProfile, successful = false) => {
    setBaseline(updated);
    form.setValues(profileValues(updated));
    form.clearErrors();
    setSaved(successful);
  };
  const initial = profileValues(baseline);
  const changes = profileChanges(initial, form.values);
  return {
    form,
    baseline,
    replace,
    saved,
    validationAttempt,
    invalid: () => setValidationAttempt((attempt) => attempt + 1),
    changes,
    dirty: Object.keys(changes).length > 0,
    modified: profileModifiedFields(initial, form.values),
  };
}

function useProfileConflict(queryKey: StoreProfileQueryKey, language: StoreLanguage) {
  const queryClient = useQueryClient();
  const [code, setCode] = useState<string | null>(null);
  const [reviewed, setReviewed] = useState(false);
  const refresh = useMutation({
    onMutate: () => setReviewed(false),
    mutationFn: async () => {
      await queryClient.cancelQueries({ queryKey, exact: true });
      if (code === "store_changed") {
        await queryClient.invalidateQueries({ queryKey: CURRENT_USER_QUERY_KEY });
      }
      return queryClient.fetchQuery({
        queryKey,
        queryFn: ({ signal }) => getStoreProfile(language, signal),
        staleTime: 0,
      });
    },
    onSuccess: () => setReviewed(true),
  });
  return {
    code,
    reviewed,
    refresh,
    latest: () => queryClient.getQueryData<ManagerStoreProfile>(queryKey),
    refuse: (error: StoreProfileFailed) => {
      if (!["opening_hours_changed", "store_changed"].includes(error.code)) return;
      setCode(error.code);
      setReviewed(false);
      refresh.reset();
    },
    clear: () => {
      setCode(null);
      setReviewed(false);
      refresh.reset();
    },
  };
}

function usePristineProfile(
  profile: ManagerStoreProfile,
  draft: Draft,
  blocked: boolean,
  queryKey: StoreProfileQueryKey,
) {
  const queryClient = useQueryClient();
  useEffect(() => {
    if (draft.dirty || blocked) return;
    if (queryClient.getQueryData(queryKey) !== profile || profile.id !== draft.baseline.id) return;
    if (profile !== draft.baseline) draft.replace(profile);
  }, [profile, draft, blocked, queryClient, queryKey]);
}

export function useStoreProfileEditor(
  profile: ManagerStoreProfile,
  queryKey: StoreProfileQueryKey,
  language: StoreLanguage,
) {
  const conflict = useProfileConflict(queryKey, language);
  const draft = useProfileDraft(profile);
  const mutation = useProfileSave({ draft, conflict, queryKey, language });
  useEffect(() => {
    if (mutation.isError && mutation.context !== draft.form.values) mutation.reset();
  }, [draft.form.values, mutation]);
  usePristineProfile(profile, draft, mutation.isPending || Boolean(conflict.code), queryKey);
  const canReset =
    !conflict.code || (conflict.code === "opening_hours_changed" && conflict.reviewed);
  const reset = () => {
    if (mutation.isPending || !canReset) return;
    const latest = conflict.latest() ?? profile;
    if (latest.id !== draft.baseline.id) return;
    draft.replace(latest);
    mutation.reset();
    conflict.clear();
  };
  return {
    ...draft,
    mutation,
    conflict,
    canReset,
    submit: draft.form.onSubmit(() => {
      if (!conflict.code && draft.dirty) mutation.mutate(draft.changes);
    }, draft.invalid),
    reset,
  };
}
