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
  render(
    <PublicInfoStep requests={requests} isChecking={false} error="" onRecheck={() => {}} onRemove={() => {}} onRestore={() => {}} />,
  );
}

beforeEach(() => {
  searchMock.mockReset();
});

const LEAD = { title: "PWD RTI disclosures", url: "https://pwddelhi.gov.in/rti", snippet: "Section 4(1)(b)" };

test("only requests nothing was found for are searched, on their own, without a click", async () => {
  searchMock.mockResolvedValue({ leads: [LEAD], searchedAt: "2026-12-08T09:00:00Z", fromCache: false });
  renderStep([FOUND, NOT_FOUND]);

  await screen.findByRole("link", { name: /PWD RTI disclosures/ });
  expect(searchMock).toHaveBeenCalledTimes(1);
  expect(searchMock).toHaveBeenCalledWith(NOT_FOUND);
  expect(screen.queryByRole("button", { name: /search official websites/i })).toBeNull();
});

test("leads are shown as unchecked possible sources, counted in the headline, and the request stays not public", async () => {
  searchMock.mockResolvedValue({ leads: [LEAD], searchedAt: "2026-12-08T09:00:00Z", fromCache: false });
  renderStep([NOT_FOUND]);

  expect(screen.getByRole("status").textContent).toMatch(/searching official websites/i);
  const link = await screen.findByRole("link", { name: /PWD RTI disclosures/ });
  expect(link.getAttribute("href")).toBe("https://pwddelhi.gov.in/rti");
  expect(screen.getByText(/not checked by us/i)).toBeTruthy();
  expect(screen.queryByText("Already public")).toBeNull();
  expect(screen.getByRole("status").textContent).toBe("1 of 1 request has possible sources on official websites.");
});

test("the headline adds web finds to what our records found", async () => {
  searchMock.mockResolvedValue({ leads: [LEAD], searchedAt: "2026-12-08T09:00:00Z", fromCache: false });
  renderStep([FOUND, NOT_FOUND, { ...NOT_FOUND, id: "RQ-003", title: "Contractor bills" }]);

  await screen.findAllByRole("link", { name: /PWD RTI disclosures/ });
  expect(screen.getByRole("status").textContent).toBe(
    "1 of 3 requests may already be public. 2 more have possible sources on official websites.",
  );
});

test("no leads says so", async () => {
  searchMock.mockResolvedValue({ leads: [], searchedAt: "2026-12-08T09:00:00Z", fromCache: true });
  renderStep([NOT_FOUND]);

  expect(await screen.findByText(/no pages on official/i)).toBeTruthy();
  expect(screen.getByRole("status").textContent).toMatch(/nothing found already public/i);
});

test("nothing is searched while the records check is still running", () => {
  render(
    <PublicInfoStep requests={[NOT_FOUND]} isChecking={true} error="" onRecheck={() => {}} onRemove={() => {}} onRestore={() => {}} />,
  );

  expect(searchMock).not.toHaveBeenCalled();
});

test("the server's reason is shown when it cannot search, with a retry", async () => {
  searchMock.mockRejectedValueOnce(new Error("The web search limit has been reached. Please try again later."));
  searchMock.mockResolvedValueOnce({ leads: [], searchedAt: "2026-12-08T09:00:00Z", fromCache: false });
  renderStep([NOT_FOUND]);

  expect(await screen.findByText(/limit has been reached/i)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: /try again/i }));
  expect(await screen.findByText(/no pages on official/i)).toBeTruthy();
  expect(searchMock).toHaveBeenCalledTimes(2);
});

test("a long list shows two pages first, and file links get a readable name", async () => {
  const lead = (n: number) => ({
    title: `https://ncrpb.nic.in/pdf_files/Completed-Project-${n}.pdf`,
    url: `https://ncrpb.nic.in/pdf_files/Completed-Project-${n}.pdf`,
    snippet: "",
  });
  searchMock.mockResolvedValue({
    leads: [lead(1), lead(2), lead(3), { title: "03_pppacMinutes_11_10_06", url: "https://www.pppinindia.gov.in/x/03_pppacMinutes_11_10_06", snippet: "" }],
    searchedAt: "2026-12-08T09:00:00Z",
    fromCache: false,
  });
  renderStep([NOT_FOUND]);

  expect(await screen.findByRole("link", { name: "Completed Project 1 (PDF)" })).toBeTruthy();
  expect(screen.getAllByRole("link")).toHaveLength(2);

  fireEvent.click(screen.getByRole("button", { name: "Show 2 more" }));
  expect(screen.getAllByRole("link")).toHaveLength(4);
  expect(screen.getByRole("link", { name: "03 pppacMinutes 11 10 06" })).toBeTruthy();
});
