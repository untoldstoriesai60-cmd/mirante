import { createRoot } from "react-dom/client";
import "../src/styles.css";
import Coastal from "../src/pages/Coastal";

createRoot(document.getElementById("monitor")!).render(<Coastal />);
