import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-[28rem] flex-col justify-center px-6 text-center">
      <h1 className="text-2xl">That page is not here</h1>
      <p className="mt-2 text-sm text-soft">The link may be old, or you may not have access to it.</p>
      <Link to="/" className="btn btn-primary mt-4 self-center">
        Back to AXIOM
      </Link>
    </div>
  );
}
