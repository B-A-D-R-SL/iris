// AI contribution: 50% or more AI-generated
import { Navigate } from "react-router";

import { Team } from "../../areas/store/pages/Team";
import { useCurrentUser } from "../../shared/auth/currentUser";
import { homePathFor } from "../../shared/auth/roles";

/** Follow the session's advertised Team capability before loading the page. */
export function StoreTeamRoute() {
  const { data: user } = useCurrentUser();
  if (user && !user.can_manage_store_team) {
    return <Navigate to={homePathFor(user.role)} replace />;
  }
  return <Team />;
}
