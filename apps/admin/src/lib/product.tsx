import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

import { getActiveSite, setActiveSite, type SiteSlug } from "./api";

interface ProductContextValue {
  site: SiteSlug;
  setSite: (site: SiteSlug) => void;
}

const ProductContext = createContext<ProductContextValue | null>(null);

export function ProductProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [site, setSiteState] = useState<SiteSlug>(() => getActiveSite());

  const value = useMemo<ProductContextValue>(
    () => ({
      site,
      setSite: (next) => {
        if (next === site) return;
        setActiveSite(next);
        // Cached queries are scoped to the previous product; drop them so
        // every page refetches with the new site.
        queryClient.clear();
        setSiteState(next);
      },
    }),
    [site, queryClient],
  );

  return <ProductContext.Provider value={value}>{children}</ProductContext.Provider>;
}

export function useProduct(): ProductContextValue {
  const context = useContext(ProductContext);
  if (!context) {
    throw new Error("useProduct must be used inside ProductProvider");
  }
  return context;
}
