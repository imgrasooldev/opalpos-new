/** A shop's own role (see backend app/modules/team). */
export type Role = {
  id: string;
  name: string;
  permissions: string[];
  pin_login: boolean;
  users: number;
};
