// AI contribution: 50% or more AI-generated
/** Manager contact and pickup details; store identity and activation remain read-only. */
import { Button, Group, Stack, Text } from "@mantine/core";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

import { OpeningHoursField } from "../../../features/stores/OpeningHoursField";
import {
  StoreProfileFailed,
  type ManagerStoreProfile,
  type StoreLanguage,
  type StoreProfileQueryKey,
} from "../../../features/stores/profileApi";
import { StoreCard } from "../../../features/stores/StoreFormCards";
import {
  HOURS_INVALID,
  hoursErrors,
  markModified,
  type Day,
  type DayValue,
} from "../../../features/stores/storeForm";
import { useStoreProfileEditor } from "../../../features/stores/useStoreProfileEditor";
import { FieldError, PhoneField, TextField } from "../../../shared/forms";
import { Notice } from "../../../shared/ui";

const KEY = "store.profile";
type Editor = ReturnType<typeof useStoreProfileEditor>;

function StoreIdentity({ profile }: { profile: ManagerStoreProfile }) {
  const { t } = useTranslation();
  const unit = profile.unit ? `, ${profile.unit}` : "";
  return (
    <StoreCard title={t(`${KEY}.identityTitle`)}>
      <Text fw={600}>{profile.name}</Text>
      <Text>{`${profile.street_number} ${profile.street_name}${unit}`}</Text>
      <Text>{`${profile.city}, ${profile.postal_code}`}</Text>
      <Text size="sm" c="dimmed">
        {t(`${KEY}.identityHelp`)}
      </Text>
    </StoreCard>
  );
}

function ProfileErrors({ editor }: { editor: Editor }) {
  const { t } = useTranslation();
  const summary = useRef<HTMLDivElement>(null);
  const count = Object.keys(editor.form.errors).length;
  const errorTitle = t(`${KEY}.${count === 1 ? "errorsOne" : "errorsMany"}`, { count });
  const error = editor.mutation.error;
  useEffect(() => {
    if (editor.validationAttempt) summary.current?.focus();
  }, [editor.validationAttempt]);
  useEffect(() => {
    if (error) summary.current?.focus();
  }, [error]);
  const message =
    error instanceof StoreProfileFailed && error.message
      ? error.message
      : t(
          `${KEY}.${error instanceof StoreProfileFailed && error.status === null ? "networkError" : "saveError"}`,
        );
  return (
    <div ref={summary} tabIndex={-1} role="group" aria-label={t(`${KEY}.errorSummary`)}>
      {count > 0 && <Notice type="error" title={errorTitle} />}
      {error && (
        <Notice type="error" title={t(`${KEY}.notSaved`)}>
          {message}
        </Notice>
      )}
    </div>
  );
}

function ProfileNotices({ profile, editor }: { profile: ManagerStoreProfile; editor: Editor }) {
  const { t } = useTranslation();
  return (
    <>
      {!profile.is_active && (
        <Notice type="info" title={t(`${KEY}.inactiveTitle`)}>
          {t(`${KEY}.inactiveHelp`)}
        </Notice>
      )}
      {editor.dirty && <Notice type="warning" title={t(`${KEY}.unsaved`)} />}
      <ProfileConflict editor={editor} />
      <ProfileErrors editor={editor} />
      {editor.saved && <Notice type="success" title={t(`${KEY}.saved`)} />}
    </>
  );
}

function ProfileConflict({ editor }: { editor: Editor }) {
  const { t } = useTranslation();
  const { conflict } = editor;
  if (!conflict.code) return null;
  const hoursChanged = conflict.code === "opening_hours_changed";
  return (
    <Notice
      type="warning"
      title={t(`${KEY}.${hoursChanged ? "hoursConflictTitle" : "sessionChanged"}`)}
    >
      <Stack gap="sm">
        <Text size="sm">
          {t(`${KEY}.${hoursChanged ? "hoursConflictHelp" : "storeConflictHelp"}`)}
        </Text>
        {conflict.reviewed && hoursChanged && (
          <Text size="sm">{t(`${KEY}.hoursConflictReviewed`)}</Text>
        )}
        {conflict.refresh.isError && <Text size="sm">{t(`${KEY}.refreshFailed`)}</Text>}
        <Button
          variant="default"
          loading={conflict.refresh.isPending}
          onClick={() => conflict.refresh.mutate()}
        >
          {t(`${KEY}.refresh`)}
        </Button>
      </Stack>
    </Notice>
  );
}

function ContactFields({ editor }: { editor: Editor }) {
  const { t } = useTranslation();
  return (
    <StoreCard title={t(`${KEY}.contactTitle`)}>
      <PhoneField
        label={markModified(t("store.details.phone"), editor.modified.has("phone"))}
        {...editor.form.getInputProps("phone")}
      />
      <TextField
        label={markModified(t("store.details.email"), editor.modified.has("email"))}
        description={t(`${KEY}.emailHelp`)}
        type="email"
        autoComplete="email"
        {...editor.form.getInputProps("email")}
      />
    </StoreCard>
  );
}

function HoursFields({ profile, editor }: { profile: ManagerStoreProfile; editor: Editor }) {
  const { t } = useTranslation();
  const { form } = editor;
  const error = form.errors.hours;
  const errors = error ? hoursErrors(form.values.hours) : {};
  const modified = [...editor.modified].some((field) => field.startsWith("hours."));
  const changeDay = (day: Day, value: DayValue) => {
    const updated = { ...form.values.hours, [day]: value };
    form.setFieldValue(`hours.${day}`, value);
    if (error && Object.keys(hoursErrors(updated)).length === 0) form.clearFieldError("hours");
  };
  return (
    <StoreCard title={markModified(t("store.details.openingHours"), modified)}>
      <Text size="sm" c="dimmed">
        {t(`${KEY}.hoursHelp`)}
      </Text>
      <OpeningHoursField
        compact
        value={form.values.hours}
        errors={errors}
        notes={profile.opening_hours.notes}
        modified={editor.modified}
        onChange={changeDay}
      />
      {typeof error === "string" && error !== HOURS_INVALID && <FieldError>{error}</FieldError>}
    </StoreCard>
  );
}

function InstructionFields({ editor }: { editor: Editor }) {
  const { t } = useTranslation();
  return (
    <StoreCard title={t("store.details.pickupInstructions")}>
      <TextField
        label={markModified(
          t("store.details.pickupInstructions"),
          editor.modified.has("pickup_instructions"),
        )}
        optional
        multiline
        maxLength={300}
        {...editor.form.getInputProps("pickup_instructions")}
      />
    </StoreCard>
  );
}

interface StoreProfileFormProps {
  profile: ManagerStoreProfile;
  queryKey: StoreProfileQueryKey;
  language: StoreLanguage;
}

function ProfileActions({ editor }: { editor: Editor }) {
  const { t } = useTranslation();
  return (
    <Group grow>
      <Button
        variant="default"
        onClick={editor.reset}
        disabled={
          (!editor.dirty && !editor.conflict.code) ||
          editor.mutation.isPending ||
          !editor.canReset ||
          editor.conflict.refresh.isPending
        }
      >
        {t(`${KEY}.cancel`)}
      </Button>
      <Button
        type="submit"
        loading={editor.mutation.isPending}
        disabled={!editor.dirty || Boolean(editor.conflict.code)}
      >
        {t(`${KEY}.save`)}
      </Button>
    </Group>
  );
}

export function StoreProfileForm({ profile, queryKey, language }: StoreProfileFormProps) {
  const editor = useStoreProfileEditor(profile, queryKey, language);
  return (
    <form noValidate onSubmit={editor.submit}>
      <Stack p="md" gap="md">
        <ProfileNotices profile={profile} editor={editor} />
        <StoreIdentity profile={profile} />
        <fieldset
          disabled={editor.mutation.isPending}
          style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}
        >
          <Stack gap="md">
            <ContactFields editor={editor} />
            <HoursFields profile={profile} editor={editor} />
            <InstructionFields editor={editor} />
          </Stack>
        </fieldset>
        <ProfileActions editor={editor} />
      </Stack>
    </form>
  );
}
