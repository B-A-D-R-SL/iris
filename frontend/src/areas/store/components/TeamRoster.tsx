// AI contribution: 50% or more AI-generated
/** Show the server's roster and confirm only removals it advertises. */
import { Button, Group, Modal, Paper, Stack, Text, Title } from "@mantine/core";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { StoreTeamFailed, type StoreTeamMember } from "../../../features/stores/teamApi";
import {
  useStoreTeamMutation,
  type TeamMutationOptions,
} from "../../../features/stores/useStoreTeamMutation";
import { EmptyState, Notice } from "../../../shared/ui";

const KEY = "store.team";
type Options = Pick<TeamMutationOptions, "expected" | "queryKey" | "language">;
interface RosterProps extends Options {
  members: StoreTeamMember[];
}
const memberName = (member: StoreTeamMember) => `${member.first_name} ${member.last_name}`.trim();

function useRemoval(props: RosterProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [removed, setRemoved] = useState(false);
  const action = useStoreTeamMutation({
    ...props,
    onSuccess: () => {
      setSelectedId(null);
      setRemoved(true);
    },
  });
  const open = (member: StoreTeamMember) => {
    action.mutation.reset();
    setRemoved(false);
    setSelectedId(member.id);
  };
  return {
    ...action,
    removed,
    open,
    member: props.members.find((member) => member.id === selectedId),
    close: () => {
      if (!action.mutation.isPending) setSelectedId(null);
    },
  };
}

type Removal = ReturnType<typeof useRemoval>;

function RemovalError({ flow, language }: { flow: Removal; language: Options["language"] }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  const error = flow.mutation.error;
  useEffect(() => {
    if (error) ref.current?.focus();
  }, [error]);
  const message =
    error instanceof StoreTeamFailed &&
    error.message &&
    flow.mutation.context?.language === language
      ? error.message
      : t(`${KEY}.removeFailed`);
  return (
    <div ref={ref} tabIndex={-1}>
      {error && <Notice type="error">{message}</Notice>}
      {flow.blocked && <Notice type="error">{t(`${KEY}.sessionChanged`)}</Notice>}
    </div>
  );
}

function RemoveMemberDialog({ flow, language }: { flow: Removal; language: Options["language"] }) {
  const { t } = useTranslation();
  const pending = flow.mutation.isPending;
  const member = flow.member;
  return (
    <Modal
      opened={Boolean(member)}
      onClose={flow.close}
      title={t(`${KEY}.removeTitle`)}
      closeOnEscape={!pending}
      closeOnClickOutside={!pending}
      withCloseButton={!pending}
    >
      {member && (
        <Stack gap="md">
          <Text>{t(`${KEY}.removeHelp`, { name: memberName(member), email: member.email })}</Text>
          <RemovalError flow={flow} language={language} />
          <Group justify="flex-end">
            <Button variant="default" onClick={flow.close} disabled={pending}>
              {t(`${KEY}.cancel`)}
            </Button>
            <Button
              color="danger"
              loading={pending}
              disabled={!member.can_remove || flow.blocked}
              onClick={() => flow.mutation.mutate({ kind: "remove", memberId: member.id })}
            >
              {t(`${KEY}.confirmRemove`)}
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

function MemberRow({ member, flow }: { member: StoreTeamMember; flow: Removal }) {
  const { t } = useTranslation();
  return (
    <Paper component="li" withBorder p="md">
      <Stack gap="xs" align="flex-start">
        <Text fw={600}>{memberName(member)}</Text>
        <Text size="sm">{member.email}</Text>
        <Text size="sm">
          {t(`${KEY}.${member.role === "store_manager" ? "managerRole" : "staffRole"}`)}
        </Text>
        {member.can_remove && (
          <Button
            variant="outline"
            color="danger"
            disabled={flow.mutation.isPending || flow.blocked}
            aria-label={t(`${KEY}.removeName`, { name: memberName(member) })}
            onClick={() => flow.open(member)}
          >
            {t(`${KEY}.remove`)}
          </Button>
        )}
      </Stack>
    </Paper>
  );
}

export function TeamRoster(props: RosterProps) {
  const { t } = useTranslation();
  const flow = useRemoval(props);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (flow.removed) heading.current?.focus();
  }, [flow.removed]);
  return (
    <section aria-labelledby="team-members-title">
      <Stack gap="md">
        <Title ref={heading} tabIndex={-1} order={2} size="h3" id="team-members-title">
          {t(`${KEY}.membersTitle`)}
        </Title>
        {flow.removed && <Notice type="success">{t(`${KEY}.removed`)}</Notice>}
        {props.members.length === 0 ? (
          <EmptyState title={t(`${KEY}.empty`)} />
        ) : (
          <Stack component="ul" gap="sm" style={{ listStyle: "none", padding: 0, margin: 0 }}>
            {props.members.map((member) => (
              <MemberRow key={member.id} member={member} flow={flow} />
            ))}
          </Stack>
        )}
      </Stack>
      <RemoveMemberDialog flow={flow} language={props.language} />
    </section>
  );
}
