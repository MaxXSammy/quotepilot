import { useUsers } from "../api/queries";
import { Empty, ErrorState, Loading } from "../components/states";
import { Card, PageHeader } from "../components/ui";
import { ROLE_LABELS } from "../labels";

export function UsersPage() {
  const users = useUsers();
  return (
    <>
      <PageHeader title="Benutzer" subtitle="Nur für Admins" />
      <Card>
        {users.isPending && <Loading />}
        {users.isError && (
          <ErrorState message={users.error.message} onRetry={() => void users.refetch()} />
        )}
        {users.data?.length === 0 && <Empty>Es gibt noch keine Benutzer.</Empty>}
        {!!users.data?.length && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-slate-600">
                <tr>
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">E-Mail</th>
                  <th className="py-2 pr-4">Rollen</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {users.data.map((user) => (
                  <tr key={user.id} className="border-t border-slate-200">
                    <td className="py-2 pr-4">{user.display_name}</td>
                    <td className="py-2 pr-4">{user.email}</td>
                    <td className="py-2 pr-4">
                      {user.roles.map((role) => ROLE_LABELS[role]).join(", ")}
                    </td>
                    <td className="py-2">{user.active ? "aktiv" : "gesperrt"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
