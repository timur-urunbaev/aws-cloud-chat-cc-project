import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Redirect, Route, Switch } from "wouter";
import { onSignedOut } from "./api/client";
import { queryClient, useMe, useSaveMe, type Me } from "./api/queries";
import { Notice } from "./components/Notice";
import { Sidebar } from "./components/Sidebar";
import { useDesktop } from "./components/useMedia";
import { setLanguage, takeChosen } from "./i18n";
import { Chat, NewChat } from "./pages/Chat";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";
import { Settings } from "./pages/Settings";

export type Session = "signed-in" | "signed-out" | "failed";

export function App({ session: first }: { session: Session }) {
  const [session, setSession] = useState(first);
  useEffect(
    () =>
      onSignedOut(() => {
        queryClient.clear();
        setSession("signed-out");
      }),
    [],
  );
  return session === "signed-in" ? <Main /> : <Login failed={session === "failed"} />;
}

function Main() {
  const { t } = useTranslation();
  const { data: me, isError, refetch } = useMe();
  const { mutate: save } = useSaveMe();
  const language = me?.language;
  useEffect(() => {
    if (!language) return;
    const chosen = takeChosen();
    setLanguage(chosen ?? language);
    if (chosen && chosen !== language) save({ language: chosen });
  }, [language, save]);
  if (me) return <Pages me={me} />;
  return isError ? (
    <Notice text={t("loadFailed")} action={t("retry")} onAction={() => void refetch()} />
  ) : (
    <Notice />
  );
}

function Pages({ me }: { me: Me }) {
  const desktop = useDesktop();
  return (
    <Switch>
      <Route path="/settings">
        <Settings me={me} />
      </Route>
      <Route>
        <div className="flex h-full md:gap-2.5 md:p-2.5">
          {desktop && <Sidebar me={me} />}
          <Switch>
            <Route path="/">{desktop ? <NewChat me={me} /> : <Home me={me} />}</Route>
            <Route path="/new">
              <NewChat me={me} />
            </Route>
            <Route path="/c/:id">{({ id }) => <Chat key={id} id={id} />}</Route>
            <Route>
              <Redirect to="/" replace />
            </Route>
          </Switch>
        </div>
      </Route>
    </Switch>
  );
}
