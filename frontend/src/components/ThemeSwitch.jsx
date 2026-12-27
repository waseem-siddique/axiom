import { useTheme } from "../lib/theme.jsx";
import Icon from "./Icon.jsx";
import SegmentedTabs from "./SegmentedTabs.jsx";

const OPTIONS = [
  { value: "light", label: "Light mode", icon: "sun" },
  { value: "dark", label: "Dark mode", icon: "moon" },
  { value: "system", label: "System theme", icon: "auto" },
];

export default function ThemeSwitch() {
  const { theme, resolved, setTheme } = useTheme();

  return (
    <SegmentedTabs
      role="group"
      ariaLabel={`Theme, currently ${resolved}`}
      title={`Theme: ${theme === "system" ? `System (${resolved})` : theme}`}
      value={theme}
      onChange={setTheme}
      buttonClassName="h-7 w-7 px-0"
      items={OPTIONS.map((option) => ({
        value: option.value,
        ariaLabel: option.label,
        title: option.label,
        render: () => (
          <>
            <Icon name={option.icon} size={15} />
            <span className="sr-only">{option.label}</span>
          </>
        ),
      }))}
    />
  );
}
