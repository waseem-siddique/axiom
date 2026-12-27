// The project team, as printed on the thesis title page and the abstract.
// Every page shows these names in the footer; the landing page shows them in
// full under About us.
export const TEAM = [
  { name: "Mohammed Waseem Siddique", roll: "24285A0501" },
  { name: "Ramaka Karthikeya Sharma", roll: "23281A0506" },
  { name: "Sardar Balwinder Singh", roll: "23281A0545" },
  { name: "Narala Hrushikesh", roll: "23281A0551" },
];

export const GUIDE = {
  name: "Mr. N. Gowtham Kumar",
  role: "Assistant Professor in CSE",
};

export const DEPARTMENT =
  "Department of Computer Science & Engineering, Kamala Institute of Technology & Science";

export const PROJECT_TITLE = "AI-Powered Academic Intervention Planning & Student Success Platform";

export const TEAM_LINE = TEAM.map((member) => member.name).join(" · ");
