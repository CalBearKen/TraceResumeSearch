export interface SiteConfig {
  language: string;
  brandName: string;
  copyright: string;
}

export interface NavigationConfig {
  infoLinkLabel: string;
}

export interface ContactEntry {
  label: string;
  value: string;
  href?: string;
}

export interface InfoPageConfig {
  backLinkLabel: string;
  eyebrow: string;
  title: string;
  paragraphs: string[];
  contactLabel: string;
  contactEntries: ContactEntry[];
}

export interface OverlayConfig {
  frameDetailLabel: string;
  fileLabel: string;
  seriesLabel: string;
  closeLabel: string;
}

export interface ImageItem {
  src: string;
  category: string;
  title: string;
  description: string;
}

export interface GalleryConfig {
  images: ImageItem[];
}

export const siteConfig: SiteConfig = {
  language: "en",
  brandName: "ResuVortex",
  copyright: "© 2026 ResuVortex",
};

export const navigationConfig: NavigationConfig = {
  infoLinkLabel: "About",
};

export const infoPageConfig: InfoPageConfig = {
  backLinkLabel: "Back",
  eyebrow: "About — Resume Template Gallery",
  title: "Curated resume templates for every career story.",
  paragraphs: [
    "ResuVortex is a curated collection of 24 professional resume and CV templates, each designed for a specific career path and personal brand. From the clean minimalism of Swiss-inspired layouts to the bold confidence of founder-focused designs, every template serves a distinct professional narrative.",
    "The gallery is built around a WebGL cylindrical vortex — scroll to explore the full collection, click any template to see its details. Each design balances typography, whitespace, and visual hierarchy to ensure your experience speaks louder than the decoration.",
    "Whether you are a creative professional seeking something distinctive, an executive needing understated authority, or a developer wanting to showcase technical credibility, there is a template here crafted for your story.",
  ],
  contactLabel: "Contact",
  contactEntries: [
    {
      label: "Email",
      value: "hello@resuvortex.com",
      href: "mailto:hello@resuvortex.com",
    },
    {
      label: "Inquiries",
      value: "partnerships@resuvortex.com",
      href: "mailto:partnerships@resuvortex.com",
    },
    {
      label: "Location",
      value: "San Francisco, CA",
    },
    {
      label: "Templates",
      value: "24 designs, 5 categories",
    },
  ],
};

export const overlayConfig: OverlayConfig = {
  frameDetailLabel: "Template Detail",
  fileLabel: "File",
  seriesLabel: "Style",
  closeLabel: "Close",
};

export const galleryConfig: GalleryConfig = {
  images: [
    {
      src: "/images/resume_01.jpg",
      category: "Modern",
      title: "The Chronologist — No. 01",
      description:
        "A clean two-column layout with a timeline sidebar that visually organizes your career progression. The left column dedicates space for contact, skills, and education while the right presents work experience in chronological flow. Ideal for professionals with steady career growth.",
    },
    {
      src: "/images/resume_02.jpg",
      category: "Minimal",
      title: "The Essentialist — No. 02",
      description:
        "A single-column resume that embraces generous whitespace and thin horizontal rules. Inspired by Swiss design principles, every element earns its place. The serif name header commands attention while the body stays quietly confident. Perfect for those who believe less is more.",
    },
    {
      src: "/images/resume_03.jpg",
      category: "Creative",
      title: "The Visionary — No. 03",
      description:
        "Bold typography meets strategic color blocking in this creative director-worthy layout. The coral accent panel draws the eye to your credentials while the asymmetric arrangement signals creative confidence. Built for designers, art directors, and visual storytellers.",
    },
    {
      src: "/images/resume_04.jpg",
      category: "Executive",
      title: "The Strategist — No. 04",
      description:
        "Classic serif headers anchor a structured grid layout with a commanding navy header bar. This template communicates boardroom authority through conservative typography and meticulous organization. Designed for C-suite executives and senior leaders who lead with substance.",
    },
    {
      src: "/images/resume_05.jpg",
      category: "Technical",
      title: "The Architect — No. 05",
      description:
        "A skills-forward layout featuring circular progress indicators and a programming languages matrix with icon badges. Projects take center stage with clear deliverables and outcomes. The teal accent on cool gray speaks the language of engineering credibility.",
    },
    {
      src: "/images/resume_06.jpg",
      category: "Modern",
      title: "The Navigator — No. 06",
      description:
        "An asymmetric layout with a prominent circular profile section and colored underlines beneath each section header. Company logos add visual anchors to experience entries. Contemporary and approachable, this design works across industries from marketing to operations.",
    },
    {
      src: "/images/resume_07.jpg",
      category: "Minimal",
      title: "The Purist — No. 07",
      description:
        "A rigorous Swiss-style grid with hairline rules and Helvetica-grade typography. The name dominates the header in bold caps while date ranges sit cleanly in the left margin. No color, no decoration — just precise hierarchy and immaculate spacing. For the true minimalist.",
    },
    {
      src: "/images/resume_08.jpg",
      category: "Creative",
      title: "The Storyteller — No. 08",
      description:
        "Magazine-inspired layout with large italic pull quotes and a burgundy accent palette. Personal stats presented as infographic elements give this resume editorial flair. Experience reads like feature stories with clear date stamps. Made for writers, editors, and content strategists.",
    },
    {
      src: "/images/resume_09.jpg",
      category: "Executive",
      title: "The Chairman — No. 09",
      description:
        "A dark charcoal header band with gold accent line and white serif typography creates immediate gravitas. Subtle gold borders frame each section with conservative elegance. This template signals decades of leadership experience and refined professional taste.",
    },
    {
      src: "/images/resume_10.jpg",
      category: "Technical",
      title: "The Engineer — No. 10",
      description:
        "A dark-themed developer resume with syntax-highlighted code blocks and a terminal-style header. GitHub project cards show star counts and language breakdowns. The green-on-dark skills section reads like a status report. Built by developers, for developers.",
    },
    {
      src: "/images/resume_11.jpg",
      category: "Modern",
      title: "The Innovator — No. 11",
      description:
        "Card-based sections with rounded corners and colored left-border accents give this resume a contemporary product-design feel. Icons accompany every section header for quick visual scanning. The modular layout adapts beautifully to varying experience levels.",
    },
    {
      src: "/images/resume_12.jpg",
      category: "Minimal",
      title: "The Typographer — No. 12",
      description:
        "Extreme typographic hierarchy drives this design — the name commands the header in oversized bold serif while dates run vertically in the margin. Generous leading and careful measure make long content effortless to read. A love letter to type.",
    },
    {
      src: "/images/resume_13.jpg",
      category: "Creative",
      title: "The Artist — No. 13",
      description:
        "A watercolor splash in soft blue and pink anchors the header with your name overlaid. Sections overlap in a deliberate collage effect while hand-drawn style icons add personality. This template proves that creative professionals can express themselves on a single page.",
    },
    {
      src: "/images/resume_14.jpg",
      category: "Executive",
      title: "The Director — No. 14",
      description:
        "A traditional centered name in classic serif with thin horizontal rules and subtle double-line borders framing the page. Reverse-chronological experience with bold company names and conservative navy headers. Timeless professionalism for established leaders.",
    },
    {
      src: "/images/resume_15.jpg",
      category: "Technical",
      title: "The Developer — No. 15",
      description:
        "Near-black background with syntax-highlighted code blocks in green, blue, and orange. Language proficiency bars look like loading indicators and the terminal-style header sets the tone. For developers who want their resume to compile as cleanly as their code.",
    },
    {
      src: "/images/resume_16.jpg",
      category: "Modern",
      title: "The Professional — No. 16",
      description:
        "Balanced two-column design with colorful horizontal skill bars in the left sidebar and detailed work experience in the right. A soft teal accent for section headers creates visual cohesion. Versatile and approachable for mid-career professionals across industries.",
    },
    {
      src: "/images/resume_17.jpg",
      category: "Minimal",
      title: "The Academic — No. 17",
      description:
        "A formal CV format with dedicated sections for Research Interests, Grants, Teaching Experience, Publications, and Conferences. APA-formatted citations and page numbers signal scholarly rigor. Traditional serif typography throughout. For professors, researchers, and scholars.",
    },
    {
      src: "/images/resume_18.jpg",
      category: "Creative",
      title: "The Designer — No. 18",
      description:
        "Portfolio-integrated layout with thumbnail previews of key projects alongside work experience entries. A colorful geometric logo mark accompanies the bold sans-serif name. This template shows as much as it tells — ideal for UX, product, and graphic designers.",
    },
    {
      src: "/images/resume_19.jpg",
      category: "Executive",
      title: "The Partner — No. 19",
      description:
        "Refined serif and sans-serif font pairing with the name in elegant italic serif. Decorative horizontal rules in light gray separate board positions from career history. Conservative margins and understated authority signal partner-level experience.",
    },
    {
      src: "/images/resume_20.jpg",
      category: "Technical",
      title: "The Analyst — No. 20",
      description:
        "Data visualization takes center stage with bar charts, pie charts, and a skills radar chart. Key metrics displayed in large bold numbers with percentage signs. Blue and orange accent colors on a clean background. For data scientists, analysts, and quant professionals.",
    },
    {
      src: "/images/resume_21.jpg",
      category: "Modern",
      title: "The Consultant — No. 21",
      description:
        "Modular sections separated by elegant dotted dividers with colored industry tags on each experience entry. A skills matrix with star ratings at the bottom summarizes core competencies. Built for management consultants with diverse industry exposure.",
    },
    {
      src: "/images/resume_22.jpg",
      category: "Minimal",
      title: "The Editor — No. 22",
      description:
        "A newspaper-inspired broadsheet layout with the name as a dramatic masthead. Multi-column justified text and ornamental dividers between sections create editorial gravitas. For journalists, editors, and publishing professionals who understand the power of the printed word.",
    },
    {
      src: "/images/resume_23.jpg",
      category: "Creative",
      title: "The Producer — No. 23",
      description:
        "High-contrast black and white with the name in extremely large thin typography. Film credit-style role listings with precise date ranges. A single red accent dot provides the only color. Cinematic, dramatic, and unapologetically bold. For film, media, and entertainment professionals.",
    },
    {
      src: "/images/resume_24.jpg",
      category: "Executive",
      title: "The Founder — No. 24",
      description:
        "A bold statement header with the name in massive sans-serif and a powerful tagline. Revenue, users, and funding metrics displayed prominently. A vision statement and company milestones timeline tell the story of entrepreneurial success. Built for founders who have numbers to back their narrative.",
    },
  ],
};
