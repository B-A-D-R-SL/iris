// AI contribution: 50% or more AI-generated
/** Show invitations that the server says this store can replace or cancel. */
import { Button, Group, Modal, Paper, Stack, Text, Title } from "@mantine/core";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  StoreTeamFailed,
  type StoreTeamPendingInvitation,
  type TeamLanguage,
} from "../../../features/stores/teamApi";
import {
  useStoreTeamMutation,
  type TeamMutationOptions,
} from "../../../features/stores/useStoreTeamMutation";
import { EmptyState, Notice } from "../../../shared/ui";

const KEY = "store.teamPending";
const ACTIONS = ["resend", "cancelInvitation"] as const;
const roleLabels = { store_manager: "managerRole", store_staff: "staffRole" } as const;
const languageLabels = { en: "languageEn", fr: "languageFr" } as const;
const deliveryLabels = {
  pending: "deliveryPending",
  sent: "deliverySent",
  failed: "deliveryFailed",
  unknown: "deliveryUnknown",
} as const;
type PendingAction = (typeof ACTIONS)[number];
type Selection = { kind: PendingAction; invitation: StoreTeamPendingInvitation };
type PendingOutcome = "resent" | "resendDeliveryFailed" | "cancelled";
type Props = Pick<TeamMutationOptions, "expected" | "queryKey" | "language"> & {
  invitations: StoreTeamPendingInvitation[];
};

function usePendingActions(options: Props) {
  const [selection, setSelection] = useState<Selection | null>(null);
  const [outcome, setOutcome] = useState<PendingOutcome | null>(null);
  const action = useStoreTeamMutation({
    ...options,
    onSuccess: (operation, result) => {
      setSelection(null);
      setOutcome(
        operation.kind === "cancelInvitation"
          ? "cancelled"
          : result?.delivery === "failed"
            ? "resendDeliveryFailed"
            : "resent",
      );
    },
  });
  const { mutation, blocked } = action;
  return {
    selection,
    outcome,
    mutation,
    blocked,
    select: (next: Selection) => {
      mutation.reset();
      setOutcome(null);
      setSelection(next);
    },
    close: () => {
      if (!mutation.isPending) setSelection(null);
    },
    confirm: () => {
      if (selection && !mutation.isPending && !blocked) {
        mutation.mutate({ kind: selection.kind, invitationId: selection.invitation.id });
      }
    },
  };
}

type PendingFlow = ReturnType<typeof usePendingActions>;

function invitationName(invitation: StoreTeamPendingInvitation) {
  return `${invitation.first_name} ${invitation.last_name}`.trim();
}

function formatExpiry(iso: string, language: TeamLanguage) {
  return new Intl.DateTimeFormat(`${language}-CA`, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "America/Montreal",
  }).format(new Date(iso));
}

function PendingInvitationRow({
  invitation,
  flow,
  language,
}: {
  invitation: StoreTeamPendingInvitation;
  flow: PendingFlow;
  language: TeamLanguage;
}) {
  const { t } = useTranslation();
  return (
    <Paper component="li" withBorder p="md">
      <Stack gap="xs">
        <Text fw={600}>{invitationName(invitation)}</Text>
        <Text size="sm">{invitation.email}</Text>
        <Text size="sm">
          {t(`store.team.${roleLabels[invitation.role]}`)}
          {" · "}
          {t(`store.team.${languageLabels[invitation.language]}`)}
        </Text>
        <Text size="sm">
          {t(`${KEY}.expires`, { date: formatExpiry(invitation.expires_at, language) })}
        </Text>
        <Text size="sm">{t(`${KEY}.${deliveryLabels[invitation.delivery]}`)}</Text>
        <Group>
          {ACTIONS.map((kind) => (
            <Button
              key={kind}
              variant="outline"
              color={kind === "cancelInvitation" ? "danger" : undefined}
              disabled={flow.mutation.isPending || flow.blocked}
              aria-label={t(`${KEY}.${kind}Label`, { email: invitation.email })}
              onClick={() => flow.select({ kind, invitation })}
            >
              {t(`${KEY}.${kind}Action`)}
            </Button>
          ))}
        </Group>
      </Stack>
    </Paper>
  );
}

function PendingActionError({ flow, language }: { flow: PendingFlow; language: TeamLanguage }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const { error } = flow.mutation;
  useEffect(() => {
    if (error) ref.current?.focus();
  }, [error]);
  const message =
    error instanceof StoreTeamFailed && error.message && error.responseLanguage === language
      ? error.message
      : t(`${KEY}.actionFailed`);
  return (
    <div ref={ref} tabIndex={-1}>
      {error && <Notice type="error">{message}</Notice>}
      {flow.blocked && <Notice type="error">{t("store.team.sessionChanged")}</Notice>}
    </div>
  );
}

function PendingActionDialog({ flow, language }: { flow: PendingFlow; language: TeamLanguage }) {
  const { t } = useTranslation();
  const { selection, mutation } = flow;
  if (!selection) return null;
  const { kind, invitation } = selection;
  return (
    <Modal
      opened
      onClose={flow.close}
      title={t(`${KEY}.${kind}Title`)}
      closeOnEscape={!mutation.isPending}
      closeOnClickOutside={!mutation.isPending}
      withCloseButton={!mutation.isPending}
    >
      <Stack gap="md">
        <Text>{t(`${KEY}.${kind}Description`, { email: invitation.email })}</Text>
        <PendingActionError flow={flow} language={language} />
        <Group justify="flex-end">
          <Button variant="default" onClick={flow.close} disabled={mutation.isPending}>
            {t(`${KEY}.close`)}
          </Button>
          <Button
            color={kind === "cancelInvitation" ? "danger" : undefined}
            loading={mutation.isPending}
            disabled={flow.blocked}
            onClick={flow.confirm}
          >
            {t(`${KEY}.${kind}Confirm`)}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

export function TeamPendingInvitations(props: Props) {
  const { t } = useTranslation();
  const flow = usePendingActions(props);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (flow.outcome) heading.current?.focus();
  }, [flow.outcome]);
  return (
    <section aria-labelledby="team-pending-title">
      <Stack gap="md">
        <Title id="team-pending-title" ref={heading} tabIndex={-1} order={2} size="h3">
          {t(`${KEY}.title`)}
        </Title>
        {flow.outcome && (
          <Notice type={flow.outcome === "resendDeliveryFailed" ? "error" : "success"}>
            {t(`${KEY}.${flow.outcome}`)}
          </Notice>
        )}
        {props.invitations.length === 0 ? (
          <EmptyState title={t(`${KEY}.empty`)} />
        ) : (
          <Stack component="ul" gap="sm" style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {props.invitations.map((invitation) => (
              <PendingInvitationRow
                key={invitation.id}
                invitation={invitation}
                flow={flow}
                language={props.language}
              />
            ))}
          </Stack>
        )}
      </Stack>
      <PendingActionDialog flow={flow} language={props.language} />
    </section>
  );
}
