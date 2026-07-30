import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import type {ReactNode} from "react";
const client=new QueryClient({defaultOptions:{queries:{retry:2,staleTime:1500}}});
export function Providers({children}:{children:ReactNode}){
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
