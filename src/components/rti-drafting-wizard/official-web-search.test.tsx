import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { InformationRequest } from "../../types";
import { searchOfficialWebsites } from "./mocks";
import { PublicInfoStep } from "./steps";

vi.mock("./mocks", async (original) => ({
  ...(await original<typeof import("./mocks")>()),
  CAN_SEARCH_WEB: true,
  searchOfficialWebsites: vi.fn(),
}));

const searchMock = vi.mocked(searchOfficialWebsites);

const NOT_FOUND: InformationRequest = {
  id: "RQ-002",
  category: "Inspection",
  title: "Inspection reports for the road repair",
  authority: "PWD",
  period: "Last 1 year",
  quality: "good",
  publiclyAvailable: false,
};

const FOUND: InformationRequest = {
  ...NOT_FOUND,
  id: "RQ-001",
  publiclyAvailable: true,
  publicSource: { title: "PWD Delhi Work Report (live)", url: "https://pwddelhi.gov.in/project-work-report" },
};

function renderStep(requests: InformationRequest[]) {
  render(<PublicInfoStep requests={requests} isChecking={false} error="" onRecheck={() => {}} />);
}

beforeEach(() => {
  searchMock.mockReset();
});

test("only a request nothing was found for offers the official-website search", () => {
  renderStep([FOUND, NOT_FOUND]);

  expect(screen.getAllByRole("button", { name: /search official websites/i })).toHaveLength(1);
});

test("leads are shown as unchecked possible sources, and the request stays not public", async () => {
  searchMock.mockResolvedValue({
    leads: [{ title: "PWD RTI disclosures", url: "https://pwddelhi.gov.in/rti", snippet: "Section 4(1)(b)" }],
    searchedAt: "2026-12-08T09:00:00Z",
    fromCache: false,
  });
  renderStep([NOT_FOUND]);

  fireEvent.click(screen.getByRole("button", { name: /search official websites/i }));

  const link = await screen.findByRole("link", { name: /PWD RTI disclosures/ });
  expect(link.getAttribute("href")).toBe("https://pwddelhi.gov.in/rti");
  expect(searchMock).toHaveBeenCalledWith(NOT_FOUND);
  expect(screen.getByText(/not checked by us/i)).toBeTruthy();
  expect(screen.queryByText("Already public")).toBeNull();
});

test("no leads says so", async () => {
  searchMock.mockResolvedValue({ leads: [], searchedAt: "2026-12-08T09:00:00Z", fromCache: true });
  renderStep([NOT_FOUND]);

  fireEvent.click(screen.getByRole("button", { name: /search official websites/i }));

  expect(await screen.findByText(/no pages on official/i)).toBeTruthy();
});

test("the server's reason is shown when it cannot search, with a retry", async () => {
  searchMock.mockRejectedValueOnce(new Error("The web search limit has been reached. Please try again later."));
  searchMock.mockResolvedValueOnce({ leads: [], searchedAt: "2026-12-08T09:00:00Z", fromCache: false });
  renderStep([NOT_FOUND]);

  fireEvent.click(screen.getByRole("button", { name: /search official websites/i }));
  expect(await screen.findByText(/limit has been reached/i)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: /try again/i }));
  expect(await screen.findByText(/no pages on official/i)).toBeTruthy();
});
