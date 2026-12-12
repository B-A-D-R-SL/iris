// AI contribution: 50% or more AI-generated
/** Refresh only the captured store's cache after a confirmed team operation. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { CURRENT_USER_QUERY_KEY } from "../../shared/auth/currentUser";
import {
  inviteStoreTeam,
  removeStoreTeam,
  StoreTeamFailed,
  type StoreTeam,
  type StoreTeamInvitation,
  type StoreTeamKey,
  type TeamIdentity,
  type TeamLanguage,
} from "./teamApi";

export type TeamOperation =
  { kind: "invite"; values: StoreTeamInvitation } | { kind: "remove"; memberId: string };
export interface TeamMutationOptions {
  queryKey: StoreTeamKey;
  language: TeamLanguage;
  expected: TeamIdentity;
  onSuccess?: (operation: TeamOperation) => void;
  onError?: (error: Error, language: TeamLanguage) => void;
}

export function useStoreTeamMutation(options: TeamMutationOptions) {
  const client = useQueryClient();
  const [blocked, setBlocked] = useState(false);
  const mutation = useMutation({
    onMutate: () => ({ language: options.language }),
    mutationFn: (operation: TeamOperation) =>
      operation.kind === "invite"
        ? inviteStoreTeam(operation.values, options.language, options.expected)
        : removeStoreTeam(operation.memberId, options.language, options.expected),
    onSuccess: async (_, operation) => {
      await client.cancelQueries({ queryKey: options.queryKey, exact: true });
      if (operation.kind === "remove") {
        client.setQueryData<StoreTeam>(
          options.queryKey,
          (team) =>
            team && {
              ...team,
              members: team.members.filter((member) => member.id !== operation.memberId),
            },
        );
      }
      options.onSuccess?.(operation);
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
