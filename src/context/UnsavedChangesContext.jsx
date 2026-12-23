import { createContext, useCallback, useContext, useState } from 'react';
import { useNavigate } from 'react-router-dom';

const UnsavedChangesContext = createContext({
  hasUnsavedChanges: false,
  setUnsavedState: () => {},
  requestNavigation: () => true,
});

export function UnsavedChangesProvider({ children }) {
  const navigate = useNavigate();
  const [unsavedInfo, setUnsavedInfo] = useState({
    dirty: false,
    message: 'You have unsaved changes. Are you sure you want to leave this page?',
  });
  const [pendingPath, setPendingPath] = useState(null);

  const setUnsavedState = useCallback((dirty, message) => {
    setUnsavedInfo((prev) => {
      const nextMessage =
        message ||
        'You have unsaved changes. Are you sure you want to leave this page?';
      if (prev.dirty === dirty && prev.message === nextMessage) {
        return prev;
      }
      return { dirty, message: nextMessage };
    });
  }, []);

  const requestNavigation = useCallback(
    (to, event) => {
      if (!unsavedInfo.dirty) {
        return true;
      }
      event?.preventDefault();
      setPendingPath(to);
      return false;
    },
    [unsavedInfo.dirty]
  );

  const handleConfirmLeave = () => {
    const target = pendingPath;
    setPendingPath(null);
    setUnsavedInfo((prev) => ({ ...prev, dirty: false }));
    if (target) {
      navigate(target);
    }
  };

  const handleStay = () => {
    setPendingPath(null);
  };

  return (
    <UnsavedChangesContext.Provider
      value={{
        hasUnsavedChanges: unsavedInfo.dirty,
        setUnsavedState,
        requestNavigation,
      }}
    >
      {children}

      {pendingPath && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="unsaved-dialog-title"
          aria-describedby="unsaved-dialog-description"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-md rounded-xl border border-stone-200 bg-white p-6 shadow-xl">
            <h2
              id="unsaved-dialog-title"
              className="font-serif text-xl font-semibold text-slate-900"
            >
              Unsaved Changes
            </h2>
            <p
              id="unsaved-dialog-description"
              className="mt-2 text-sm leading-relaxed text-slate-600"
            >
              {unsavedInfo.message}
            </p>
            <div className="mt-6 flex flex-wrap justify-end gap-3">
              <button
                type="button"
                onClick={handleStay}
                className="rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-stone-50"
              >
                Stay on Page
              </button>
              <button
                type="button"
                onClick={handleConfirmLeave}
                className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-800"
              >
                Leave Without Saving
              </button>
            </div>
          </div>
        </div>
      )}
    </UnsavedChangesContext.Provider>
  );
}

export function useUnsavedChanges() {
  return useContext(UnsavedChangesContext);
}
