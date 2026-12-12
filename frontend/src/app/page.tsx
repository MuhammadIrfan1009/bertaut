import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { id } from "@/lib/i18n/id";

export default function HomePage() {
  return (
    <div className="space-y-8">
      <section className="space-y-4 py-4">
        <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{id.home.title}</h1>
        <p className="max-w-2xl text-base text-muted-foreground">{id.home.subtitle}</p>
        <div className="flex flex-wrap gap-3 pt-2">
          <Link href="/analyze">
            <Button size="lg">{id.home.ctaStart}</Button>
          </Link>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-3">
        {id.home.pillars.map((pillar) => (
          <Card key={pillar.title}>
            <CardHeader>
              <CardTitle>{pillar.title}</CardTitle>
              <CardDescription>{pillar.description}</CardDescription>
            </CardHeader>
            <CardContent />
          </Card>
        ))}
      </section>
    </div>
  );
}
