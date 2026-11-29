import './SystemBrand.css';

/** Platform identity only. Never use this as a merchant receipt logo. */
export default function SystemBrand({variant = 'login'}: {variant?: 'login' | 'navigation' | 'loading'}) {
  return <span className={`apex-system-brand apex-system-brand--${variant}`}>
    <img src="/branding/apexpos-system-logo.jpg" width="752" height="719"
      alt="ApexPOS system logo" decoding="async" />
  </span>;
}
