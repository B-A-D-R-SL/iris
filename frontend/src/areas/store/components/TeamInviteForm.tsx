// AI contribution: 50% or more AI-generated
/** Invite new colleagues without choosing their store or setting their password. */
import { Button, Paper, Select, Stack, Text, Title } from "@mantine/core";
import { useForm } from "@mantine/form";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  StoreTeamFailed,
  type StoreTeamInvitation,
  type StoreTeamInvitationCreated,
  type StoreTeamRole,
} from "../../../features/stores/teamApi";
import {
  useStoreTeamMutation,
  type TeamMutationOptions,
} from "../../../features/stores/useStoreTeamMutation";
import {
  allOf,
  hasLength,
  isEmail,
  isRequired,
  TextField,
  useFieldWrapper,
} from "../../../shared/forms";
import { Notice } from "../../../shared/ui";

type Options = Pick<TeamMutationOptions, "expected" | "queryKey" | "language"> & {
  invitableRoles: readonly StoreTeamRole[];
};
type InvitationDraft = Omit<StoreTeamInvitation, "role"> & { role: string | null };
type InvitationOutcome = { email: string; delivery: StoreTeamInvitationCreated["delivery"] };
const KEY = "store.team";
const roleLabels = { store_staff: "staffRole", store_manager: "managerRole" } as const;

function hasInvitableRole(
  values: InvitationDraft,
  invitableRoles: Options["invitableRoles"],
): values is StoreTeamInvitation {
  return invitableRoles.some((role) => role === values.role);
}

function invitationErrors(error: Error) {
  const errors: Record<string, string> = {};
  if (error instanceof StoreTeamFailed) {
    for (const field of ["first_name", "last_name", "email", "role", "language"]) {
      if (error.fields[field]?.[0]) errors[field] = error.fields[field][0];
    }
  }
  return errors;
}

function useInvitationDraft(invitableRoles: Options["invitableRoles"], onEdit: () => void) {
  const [outcome, setOutcome] = useState<InvitationOutcome | null>(null);
  const [fieldLanguage, setFieldLanguage] = useState<Options["language"] | null>(null);
  const form = useForm<InvitationDraft>({
    initialValues: { first_name: "", last_name: "", email: "", role: null },
    onValuesChange: () => {
      setOutcome(null);
      onEdit();
    },
    validate: {
      first_name: allOf(isRequired(), hasLength({ max: 100 })),
      last_name: allOf(isRequired(), hasLength({ max: 100 })),
      email: allOf(isRequired(), isEmail(), hasLength({ max: 254 })),
      role: (role) => isRequired()(invitableRoles.find((available) => available === role)),
    },
  });
  return { form, outcome, setOutcome, fieldLanguage, setFieldLanguage };
}

function useInvitation(options: Options) {
  const action = useStoreTeamMutation(options);
  const { mutation } = action;
  const draft = useInvitationDraft(options.invitableRoles, () => {
    if (mutation.isError) mutation.reset();
  });
  const { form } = draft;
  const [attempt, setAttempt] = useState(0);
  const submit = form.onSubmit(
    (values) => {
      if (action.blocked || mutation.isPending || !hasInvitableRole(values, options.invitableRoles))
        return;
      mutation.mutate(
        { kind: "invite", values },
        {
          onSuccess: (result) => {
            if (!result) return;
            form.reset();
            draft.setOutcome({ email: values.email.trim(), delivery: result.delivery });
            draft.setFieldLanguage(null);
          },
          onError: (error, _operation, context) => {
            form.setErrors(invitationErrors(error));
            draft.setFieldLanguage(context?.language ?? options.language);
          },
        },
      );
    },
    () => setAttempt((value) => value + 1),
  );
  return {
    ...action,
    ...draft,
    attempt,
    submit,
    language: options.language,
    invitableRoles: options.invitableRoles,
  };
}

type Flow = ReturnType<typeof useInvitation>;

function fieldProps(flow: Flow, field: keyof StoreTeamInvitation) {
  const props = flow.form.getInputProps(field);
  const sameLanguage = flow.fieldLanguage === flow.language;
  return {
    ...props,
    error: typeof props.error === "string" && !sameLanguage ? undefined : props.error,
  };
}

function InvitationSummary({ flow }: { flow: Flow }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const error = flow.mutation.error;
  const sameLanguage = flow.mutation.context?.language === flow.language;
  const count = Object.values(flow.form.errors).filter(
    (value) => flow.fieldLanguage === flow.language || typeof value !== "string",
  ).length;
  useEffect(() => {
    if (flow.attempt) ref.current?.focus();
  }, [flow.attempt]);
  useEffect(() => {
    if (error) ref.current?.focus();
  }, [error]);
  const message =
    error instanceof StoreTeamFailed && error.message && sameLanguage
      ? error.message
      : t(`${KEY}.failed`);
  return (
    <div ref={ref} tabIndex={-1} role="group" aria-label={t(`${KEY}.errorSummary`)}>
      {count > 0 && (
        <Notice
          type="error"
          title={t(count === 1 ? "shared.form.errorCountOne" : "shared.form.errorCountOther", {
            count,
          })}
        />
      )}
      {error && (
        <Notice type="error" title={t(`${KEY}.notInvited`)}>
          {message}
        </Notice>
      )}
      {flow.blocked && <Notice type="error">{t(`${KEY}.sessionChanged`)}</Notice>}
    </div>
  );
}

function RoleField({ flow }: { flow: Flow }) {
  const { t } = useTranslation();
  const wrapper = useFieldWrapper({
    label: t(`${KEY}.role`),
    error: fieldProps(flow, "role").error,
  });
  return (
    <Select
      {...wrapper}
      value={flow.invitableRoles.find((role) => role === flow.form.values.role) ?? null}
      allowDeselect={false}
      data={flow.invitableRoles.map((role) => ({
        value: role,
        label: t(`${KEY}.${roleLabels[role]}`),
      }))}
      onChange={(value) => flow.form.setFieldValue("role", value)}
    />
  );
}

function InvitationLanguageField({ flow }: { flow: Flow }) {
  const { t } = useTranslation();
  const wrapper = useFieldWrapper({
    label: t(`${KEY}.emailLanguage`),
    optional: true,
    error: fieldProps(flow, "language").error,
  });
  return (
    <Select
      {...wrapper}
      value={flow.form.values.language ?? null}
      placeholder={t(`${KEY}.emailLanguageDefault`)}
      data={[
        { value: "fr", label: t(`${KEY}.languageFr`) },
        { value: "en", label: t(`${KEY}.languageEn`) },
      ]}
      onChange={(value) =>
        flow.form.setFieldValue("language", value === "fr" || value === "en" ? value : undefined)
      }
    />
  );
}

function InvitationFields({ flow }: { flow: Flow }) {
  const { t } = useTranslation();
  return (
    <fieldset
      disabled={flow.mutation.isPending || flow.blocked}
      style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}
    >
      <Stack gap="md">
        <TextField
          label={t(`${KEY}.firstName`)}
          autoComplete="given-name"
          {...fieldProps(flow, "first_name")}
        />
        <TextField
          label={t(`${KEY}.lastName`)}
          autoComplete="family-name"
          {...fieldProps(flow, "last_name")}
        />
        <TextField
          label={t(`${KEY}.email`)}
          type="email"
          autoComplete="email"
          {...fieldProps(flow, "email")}
        />
        <RoleField flow={flow} />
        <Text size="sm" c="dimmed">
          {t(`${KEY}.roleHelp`)}
        </Text>
        <InvitationLanguageField flow={flow} />
      </Stack>
    </fieldset>
  );
}

function InvitationOutcomeNotice({ outcome }: { outcome: InvitationOutcome }) {
  const { t } = useTranslation();
  if (outcome.delivery === "failed") {
    return (
      <Notice type="error">{t(`${KEY}.createdDeliveryFailed`, { email: outcome.email })}</Notice>
    );
  }
  return <Notice type="success">{t(`${KEY}.created`, { email: outcome.email })}</Notice>;
}

export function TeamInviteForm(props: Options) {
  const { t } = useTranslation();
  const flow = useInvitation(props);
  return (
    <Paper withBorder p="md" component="section" aria-labelledby="team-invite-title">
      <form noValidate onSubmit={flow.submit}>
        <Stack gap="md">
          <Title order={2} size="h3" id="team-invite-title">
            {t(`${KEY}.inviteTitle`)}
          </Title>
          <Text size="sm">{t("shared.form.requiredNotice")}</Text>
          <Text size="sm">{t(`${KEY}.inviteHelp`)}</Text>
          {flow.outcome && <InvitationOutcomeNotice outcome={flow.outcome} />}
          <InvitationSummary flow={flow} />
          <InvitationFields flow={flow} />
          <Button type="submit" loading={flow.mutation.isPending} disabled={flow.blocked}>
            {t(`${KEY}.invite`)}
          </Button>
        </Stack>
      </form>
    </Paper>
  );
}
