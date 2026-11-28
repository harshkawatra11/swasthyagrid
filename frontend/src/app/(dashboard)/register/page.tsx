import type { Metadata } from "next";
import { RegisterView } from "./RegisterView";

export const metadata: Metadata = { title: "Voice register | SwasthyaGrid AI" };

export default function Page() {
  return <RegisterView />;
}
