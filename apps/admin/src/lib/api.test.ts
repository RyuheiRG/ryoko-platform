import { afterEach, describe, expect, it } from "vitest";

import { getActiveSite, setActiveSite, withSite } from "./api";

describe("withSite", () => {
  afterEach(() => {
    setActiveSite("landing");
  });

  it("scopes CMS requests to the selected product", () => {
    setActiveSite("blog");
    expect(getActiveSite()).toBe("blog");
    expect(withSite("/v1/admin/posts")).toBe("/v1/admin/posts?site=blog");
    expect(withSite("/v1/admin/posts?page=2")).toBe("/v1/admin/posts?page=2&site=blog");
  });

  it("leaves site listing and non-CMS paths untouched", () => {
    setActiveSite("blog");
    expect(withSite("/v1/admin/sites")).toBe("/v1/admin/sites");
    expect(withSite("/v1/public/posts")).toBe("/v1/public/posts");
    expect(withSite("/v1/auth/token")).toBe("/v1/auth/token");
  });
});
