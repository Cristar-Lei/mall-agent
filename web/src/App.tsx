import { useEffect, useState } from "react";

import { SharedView } from "./features/sharing/Share";
import WorkspacePage from "./features/workspace/WorkspacePage";

export default function App() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const update = () => setHash(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash.startsWith("#share=") ? <SharedView key={hash} /> : <WorkspacePage />;
}
