import { render } from "@testing-library/react";
import { PageCrop } from "./PageCrop";

test("overlay scales boxes to the displayed image", () => {
  const { container } = render(
    <PageCrop imageUrl="/p.png" pageWidth={2000} pageHeight={2828} bbox={[500, 1000, 1500, 1060]}
              words={[{ id: "w1", text: "12.4", box: [900, 1005, 980, 1055] }]} citedIds={["w1"]} />,
  );
  const svg = container.querySelector("svg")!;
  // The overlay draws in page pixels and scales with the image through its viewBox, at any displayed size.
  expect(svg.getAttribute("viewBox")).toBe("0 0 2000 2828");
  expect(svg.getAttribute("preserveAspectRatio")).toBe("none");
  const box = container.querySelector("rect.crop")!;
  expect([box.getAttribute("x"), box.getAttribute("width")]).toEqual(["500", "1000"]);
  const cited = container.querySelectorAll("rect.cited");
  expect(cited).toHaveLength(1);
  expect(cited[0]!.getAttribute("x")).toBe("900");
  const img = container.querySelector("img")!;
  expect(img.getAttribute("src")).toBe("/p.png");
});
