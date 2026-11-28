// AI contribution: 50% or more AI-generated
/** Save only manager-editable changes and retain the draft when the server refuses it. */
import { useForm, type UseFormReturnType } from "@mantine/form";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { CURRENT_USER_QUERY_KEY } from "../../shared/auth/currentUser";
import {
  StoreProfileFailed,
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
  type StoreProfileValues,
} from "./profileForm";

interface SaveOptions {
  form: UseFormReturnType<StoreProfileValues>;
  queryKey: StoreProfileQueryKey;
  language: StoreLanguage;
  onSaved: (values: StoreProfileValues) => void;
}

function useProfileSave({ form, queryKey, language, onSaved }: SaveOptions) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: ReturnType<typeof profileChanges>) =>
      updateStoreProfile(changes, language, queryKey[1]),
    onSuccess: (updated) => {
      const values = profileValues(updated);
      queryClient.setQueryData(queryKey, updated);
      form.setValues(values);
      form.clearErrors();
      onSaved(values);
    },
    onError: (error) => {
      form.setErrors(profileFieldErrors(error));
      if (error instanceof StoreProfileFailed && error.status === 409) {
        void queryClient.invalidateQueries({ queryKey: CURRENT_USER_QUERY_KEY });
      }
    },
  });
}

export function useStoreProfileEditor(
  profile: ManagerStoreProfile,
  queryKey: StoreProfileQueryKey,
  language: StoreLanguage,
) {
  const [baseline, setBaseline] = useState(() => profileValues(profile));
  const [saved, setSaved] = useState(false);
  const [validationAttempt, setValidationAttempt] = useState(0);
  const form = useForm({
    initialValues: baseline,
    validate: profileRules(),
    onValuesChange: () => {
      setSaved(false);
      if (mutation.isError) mutation.reset();
    },
  });
  const mutation = useProfileSave({
    form,
    queryKey,
    language,
    onSaved: (values) => {
      setBaseline(values);
      setSaved(true);
    },
  });
  const changes = profileChanges(baseline, form.values);
  const submit = form.onSubmit(
    () => {
      if (Object.keys(changes).length) mutation.mutate(changes);
    },
    () => setValidationAttempt((attempt) => attempt + 1),
  );
  const reset = () => {
    form.setValues(baseline);
    form.clearErrors();
    mutation.reset();
    setSaved(false);
  };
  return {
    form,
    mutation,
    saved,
    validationAttempt,
    submit,
    reset,
    dirty: Object.keys(changes).length > 0,
    modified: profileModifiedFields(baseline, form.values),
  };
}
