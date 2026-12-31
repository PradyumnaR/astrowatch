import { SignIn } from "@clerk/nextjs";

export default function SignInPage() {
  return (
    <div
      className="min-h-screen flex flex-col
        items-center justify-center gap-6 bg-aw-bg"
    >
      {/* AstroWatch logo above Clerk UI */}
      <div className="flex items-center gap-2">
        <div
          className="w-8 h-8 rounded-lg
            flex items-center justify-center
            bg-aw-accent/15 border border-aw-accent/30"
        >
          <div
            className="w-2.5 h-2.5 rounded-full bg-aw-accent"
          />
        </div>
        <span className="text-lg font-medium text-aw-text">
          AstroWatch
        </span>
      </div>

      {/* Clerk handles everything below */}
      <SignIn />
    </div>
  );
}
