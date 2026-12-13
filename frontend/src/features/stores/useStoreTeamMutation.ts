// AI contribution: 50% or more AI-generated
/** Refresh only the captured store's cache after a confirmed team operation. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { CURRENT_USER_QUERY_KEY } from "../../shared/auth/currentUser";
import {
  cancelStoreTeamInvitation,
  inviteStoreTeam,
  removeStoreTeam,
  resendStoreTeamInvitation,
  StoreTeamFailed,
  type StoreTeam,
  type StoreTeamInvitation,
  type StoreTeamInvitationCreated,
  type StoreTeamKey,
  type TeamIdentity,
  type TeamLanguage,
} from "./teamApi";

export type TeamOperation =
  | { kind: "invite"; values: StoreTeamInvitation }
  | { kind: "remove"; memberId: string }
  | { kind: "resend" | "cancelInvitation"; invitationId: string };
export interface TeamMutationOptions {
  queryKey: StoreTeamKey;
  language: TeamLanguage;
  expected: TeamIdentity;
  onSuccess?: (operation: TeamOperation, outcome: StoreTeamInvitationCreated | void) => void;
  onError?: (error: Error, language: TeamLanguage) => void;
}

function submitOperation(
  operation: TeamOperation,
  { language, expected }: TeamMutationOptions,
): Promise<StoreTeamInvitationCreated | void> {
  switch (operation.kind) {
    case "invite":
      return inviteStoreTeam(operation.values, language, expected);
    case "remove":
      return removeStoreTeam(operation.memberId, language, expected);
    case "resend":
      return resendStoreTeamInvitation(operation.invitationId, language, expected);
    case "cancelInvitation":
      return cancelStoreTeamInvitation(operation.invitationId, language, expected);
  }
}

function withCompletedOperation(team: StoreTeam | undefined, operation: TeamOperation) {
  if (!team || operation.kind === "invite") return team;
  if (operation.kind === "remove") {
    return { ...team, members: team.members.filter((member) => member.id !== operation.memberId) };
  }
  return {
    ...team,
    pending_invitations: team.pending_invitations.filter(
      (invitation) => invitation.id !== operation.invitationId,
    ),
  };
}

export function useStoreTeamMutation(options: TeamMutationOptions) {
  const client = useQueryClient();
  const [blocked, setBlocked] = useState(false);
  const mutation = useMutation({
    onMutate: () => ({ language: options.language }),
    mutationFn: (operation: TeamOperation) => submitOperation(operation, options),
    onSuccess: async (outcome, operation) => {
      await client.cancelQueries({ queryKey: options.queryKey, exact: true });
      if (operation.kind !== "invite") {
        client.setQueryData<StoreTeam>(options.queryKey, (team) =>
          withCompletedOperation(team, operation),
        );
      }
      options.onSuccess?.(operation, outcome);
      await client.invalidateQueries({ queryKey: options.queryKey, exact: true });
    },
    onError: (error, _operation, context) => {
      options.onError?.(error, context?.language ?? options.language);
      if (
        error instanceof StoreTeamFailed &&
        ["account_changed", "store_changed"].includes(error.code)
      ) {
        setBlocked(true);
        void client.invalidateQueries({ queryKey: CURRENT_USER_QUERY_KEY });
        void client.invalidateQueries({ queryKey: options.queryKey, exact: true });
      }
    },
  });
  return { mutation, blocked };
}
