import { PageHeader } from "../components/PageHeader";
import { useT } from "../lib/i18n";

export function NotFound() {
  const { t } = useT();
  return (
    <>
      <PageHeader title={t("Page not found")} purpose={t("This page does not exist. Use the menu on the left to go back to your checks.")} />
    </>
  );
}
