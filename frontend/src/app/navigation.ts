// AI contribution: 50% or more AI-generated
/**
 * Area navigation from the SET-11 designs and the permission matrix.
 * Capabilities returned by the current-user API control their corresponding tabs.
 */
import {
  IconBuildingStore,
  IconCategory,
  IconCirclePlus,
  IconClipboardCheck,
  IconClipboardList,
  IconHome,
  IconMapPin,
  IconMailOff,
  IconShoppingBag,
  IconTicket,
  IconUser,
  IconUsers,
  type TablerIcon,
} from "@tabler/icons-react";

import type { CurrentUser } from "../shared/auth/currentUser";
import { AREA_ROLES, type Area, type Role } from "../shared/auth/roles";

type NavCapabilities = Pick<CurrentUser, "can_manage_store_team">;

export type NavItem = {
  path: string;
  labelKey: string;
  icon: TablerIcon;
} & ({ roles: readonly Role[] } | { capability: keyof NavCapabilities });

const ADMIN: readonly Role[] = ["admin"];

export const NAVIGATION: Record<Area, readonly NavItem[]> = {
  household: [
    {
      path: "/home",
      labelKey: "app.householdNav.home",
      icon: IconHome,
      roles: AREA_ROLES.household,
    },
    {
      path: "/listings",
      labelKey: "app.householdNav.listings",
      icon: IconShoppingBag,
      roles: AREA_ROLES.household,
    },
    {
      path: "/reservations",
      labelKey: "app.householdNav.reservations",
      icon: IconTicket,
      roles: AREA_ROLES.household,
    },
  ],
  store: [
    {
      path: "/store/confirm",
      labelKey: "app.storeNav.confirm",
      icon: IconClipboardCheck,
      roles: AREA_ROLES.store,
    },
    {
      path: "/store/listings/new",
      labelKey: "app.storeNav.post",
      icon: IconCirclePlus,
      roles: AREA_ROLES.store,
    },
    {
      path: "/store/profile",
      labelKey: "app.storeNav.profile",
      icon: IconBuildingStore,
      roles: ["store_manager"],
    },
    {
      path: "/store/team",
      labelKey: "app.storeNav.team",
      icon: IconUsers,
      capability: "can_manage_store_team",
    },
  ],
  staff: [
    {
      path: "/staff/households",
      labelKey: "app.staffNav.households",
      icon: IconHome,
      roles: AREA_ROLES.staff,
    },
    {
      path: "/staff/walk-in",
      labelKey: "app.staffNav.walkIn",
      icon: IconUser,
      roles: AREA_ROLES.staff,
    },
    {
      path: "/staff/partners",
      labelKey: "app.staffNav.partners",
      icon: IconBuildingStore,
      roles: ADMIN,
    },
    {
      path: "/staff/stores",
      labelKey: "app.staffNav.stores",
      icon: IconMapPin,
      roles: ADMIN,
    },
    {
      path: "/staff/categories",
      labelKey: "app.staffNav.categories",
      icon: IconCategory,
      roles: ADMIN,
    },
    {
      path: "/staff/failed-emails",
      labelKey: "app.staffNav.failedEmails",
      icon: IconMailOff,
      roles: ADMIN,
    },
    {
      path: "/staff/audit",
      labelKey: "app.staffNav.auditLog",
      icon: IconClipboardList,
      roles: ADMIN,
    },
  ],
};

/** The visible screens of an area, in menu order. */
export function navFor(area: Area, role: Role, capabilities?: NavCapabilities): NavItem[] {
  return NAVIGATION[area].filter((item) =>
    "capability" in item ? capabilities?.[item.capability] === true : item.roles.includes(role),
  );
}

function isWithin(pathname: string, path: string): boolean {
  return pathname === path || pathname.startsWith(`${path}/`);
}

/**
 * The menu item to highlight: the longest item path that contains the current
 * page, so a sub-screen such as /listings/42 still highlights its tab.
 */
export function activeNavPath(items: readonly NavItem[], pathname: string): string | null {
  return items.reduce<string | null>(
    (best, item) =>
      isWithin(pathname, item.path) && (best === null || item.path.length > best.length)
        ? item.path
        : best,
    null,
  );
}
