import { ConfirmModal, showModal } from "@decky/ui";
import type { ReactNode } from "react";

export interface DeleteConfirmationText {
  title: string;
  description: string;
  confirm: string;
  cancel: string;
}

export type ShowDeleteModal = (modal: ReactNode) => { Close(): void };

export function showTrainerDeleteConfirmation(
  text: DeleteConfirmationText,
  show: ShowDeleteModal = showModal,
): Promise<boolean> {
  return new Promise((resolve) => {
    let modal: { Close(): void } | undefined;
    let settled = false;
    const finish = (confirmed: boolean) => {
      if (settled) return;
      settled = true;
      resolve(confirmed);
      modal?.Close();
    };
    modal = show(
      <ConfirmModal
        strTitle={text.title}
        strDescription={text.description}
        strOKButtonText={text.confirm}
        strCancelButtonText={text.cancel}
        bDestructiveWarning
        onOK={() => finish(true)}
        onCancel={() => finish(false)}
        closeModal={() => finish(false)}
      />,
    );
  });
}
