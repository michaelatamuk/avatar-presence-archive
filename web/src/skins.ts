import type { SkinInfo } from "./presence/types";

const ORBIT_SVG = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 360" role="img" aria-hidden="true" focusable="false">
  <circle class="orbit-ring" cx="180" cy="186" r="142" fill="none" stroke="currentColor" stroke-width="1.6" stroke-dasharray="2 12" stroke-linecap="round" opacity="0.65"/>
  <g class="orbit-rotor">
    <circle cx="180" cy="44" r="6.5" class="accent-fill"/>
    <circle cx="308" cy="238" r="3.5" fill="currentColor" opacity="0.6"/>
  </g>
  <ellipse class="ground-shadow" cx="180" cy="328" rx="98" ry="13" fill="#000000" opacity="0.42"/>
  <g class="figure-art">
    <line x1="180" y1="98" x2="180" y2="58" stroke="#6E7689" stroke-width="7" stroke-linecap="round"/>
    <circle class="accent-fill antenna-orb" cx="180" cy="46" r="12"/>
    <circle cx="176" cy="42" r="3.5" fill="#FFFFFF" opacity="0.8"/>

    <path class="arm arm-left" d="M74 222 C 42 226 30 252 42 276" fill="none" stroke="#272C3B" stroke-width="17" stroke-linecap="round"/>
    <circle class="hand hand-left" cx="44" cy="279" r="11.5" fill="#272C3B"/>
    <path class="arm arm-right" d="M286 222 C 318 226 330 252 318 276" fill="none" stroke="#272C3B" stroke-width="17" stroke-linecap="round"/>
    <circle class="hand hand-right" cx="316" cy="279" r="11.5" fill="#272C3B"/>

    <path d="M180 84 C 252 84 298 132 298 198 C 298 268 250 312 180 312 C 110 312 62 268 62 198 C 62 132 108 84 180 84 Z" fill="#EEE8DA"/>
    <path d="M94 246 C 112 290 150 308 180 308 C 218 308 254 290 270 254 C 246 282 214 294 180 294 C 144 294 112 280 94 246 Z" fill="#B9B09C" opacity="0.45"/>
    <path d="M96 168 C 106 132 136 110 172 106" fill="none" stroke="#FFFFFF" stroke-width="10" stroke-linecap="round" opacity="0.7"/>

    <rect x="96" y="128" width="168" height="118" rx="52" fill="#0B0E15"/>
    <rect x="96" y="128" width="168" height="118" rx="52" fill="none" stroke="#3A4256" stroke-width="3"/>
    <rect x="104" y="136" width="152" height="102" rx="44" fill="none" stroke="currentColor" stroke-width="2" opacity="0.28"/>

    <g class="eyes eyes-normal">
      <circle class="accent-fill" cx="146" cy="184" r="12.5"/>
      <circle class="accent-fill" cx="214" cy="184" r="12.5"/>
      <circle cx="150" cy="179" r="4" fill="#FFFFFF" opacity="0.92"/>
      <circle cx="218" cy="179" r="4" fill="#FFFFFF" opacity="0.92"/>
    </g>
    <g class="eyes eyes-happy">
      <path class="accent-stroke" d="M130 188 Q146 168 162 188" fill="none" stroke-width="8.5" stroke-linecap="round"/>
      <path class="accent-stroke" d="M198 188 Q214 168 230 188" fill="none" stroke-width="8.5" stroke-linecap="round"/>
    </g>
    <g class="eyes eyes-focus">
      <ellipse class="accent-fill" cx="146" cy="182" rx="10.5" ry="6.5"/>
      <ellipse class="accent-fill" cx="214" cy="182" rx="10.5" ry="6.5"/>
      <circle cx="149" cy="180" r="2.4" fill="#FFFFFF" opacity="0.85"/>
      <circle cx="217" cy="180" r="2.4" fill="#FFFFFF" opacity="0.85"/>
      <path class="accent-stroke" d="M128 166 L160 171" stroke-width="4.5" stroke-linecap="round"/>
      <path class="accent-stroke" d="M232 166 L200 171" stroke-width="4.5" stroke-linecap="round"/>
    </g>
    <g class="eyes eyes-worried">
      <circle class="accent-fill" cx="146" cy="186" r="11.5"/>
      <circle class="accent-fill" cx="214" cy="186" r="11.5"/>
      <circle cx="150" cy="182" r="3.6" fill="#FFFFFF" opacity="0.9"/>
      <circle cx="218" cy="182" r="3.6" fill="#FFFFFF" opacity="0.9"/>
      <path class="accent-stroke" d="M128 164 L160 171" stroke-width="4.5" stroke-linecap="round"/>
      <path class="accent-stroke" d="M232 164 L200 171" stroke-width="4.5" stroke-linecap="round"/>
    </g>

    <ellipse class="cheek" cx="124" cy="214" rx="11" ry="5.5" fill="#8FB0FF" opacity="0.65"/>
    <ellipse class="cheek" cx="236" cy="214" rx="11" ry="5.5" fill="#8FB0FF" opacity="0.65"/>

    <path class="mouth mouth-smile accent-stroke" d="M166 214 Q180 228 194 214" fill="none" stroke-width="5.5" stroke-linecap="round"/>
    <line class="mouth mouth-flat accent-stroke" x1="168" y1="219" x2="192" y2="219" stroke-width="5.5" stroke-linecap="round"/>
    <ellipse class="mouth mouth-talk accent-fill" cx="180" cy="218" rx="11.5" ry="8.5"/>
  </g>

  <g class="prop prop-think">
    <circle cx="296" cy="104" r="5" fill="currentColor"/><circle cx="314" cy="88" r="7" fill="currentColor"/><circle cx="338" cy="68" r="9" fill="currentColor"/>
  </g>
  <g class="prop prop-work">
    <circle cx="310" cy="90" r="27" fill="#07152B" stroke="#58E0A8" stroke-width="4"/>
    <path d="M298 90 H322 M310 78 V102" stroke="#58E0A8" stroke-width="6" stroke-linecap="round"/>
  </g>
  <g class="prop prop-approval">
    <rect x="276" y="58" width="70" height="70" rx="22" fill="#2b2612" stroke="#FFD43B" stroke-width="4"/>
    <path d="M311 76 V96" stroke="#FFD43B" stroke-width="8" stroke-linecap="round"/>
    <circle cx="311" cy="110" r="4.5" fill="#FFD43B"/>
  </g>
  <g class="prop prop-input">
    <circle cx="312" cy="92" r="34" fill="#0b2138" stroke="#7FB2FF" stroke-width="4"/>
    <path d="M299 82 Q301 68 314 69 Q329 70 327 84 Q325 93 315 96 V101" fill="none" stroke="#7FB2FF" stroke-width="7" stroke-linecap="round"/>
    <circle cx="315" cy="112" r="4.2" fill="#7FB2FF"/>
  </g>
  <g class="prop prop-done">
    <circle cx="312" cy="92" r="32" fill="#07271f" stroke="#58E0A8" stroke-width="4"/>
    <path d="M296 92 L308 104 L330 80" fill="none" stroke="#58E0A8" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g class="prop prop-failed">
    <circle cx="312" cy="92" r="32" fill="#2b1118" stroke="#FF7A8A" stroke-width="4"/>
    <path d="M312 75 V96" stroke="#FF7A8A" stroke-width="8" stroke-linecap="round"/>
    <circle cx="312" cy="109" r="4.5" fill="#FF7A8A"/>
  </g>
  <g class="prop prop-cancel">
    <circle cx="312" cy="92" r="32" fill="#101c2e" stroke="#A9B6C8" stroke-width="4"/>
    <path d="M298 92 H326" stroke="#A9B6C8" stroke-width="8" stroke-linecap="round"/>
  </g>
  <path class="sparkle sparkle-one" d="M310 54 l5 12 12 5 -12 5 -5 12 -5 -12 -12 -5 12 -5 z" fill="#FFD43B"/>
  <path class="sparkle sparkle-two" d="M338 132 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3 z" fill="#58E0A8" opacity="0.8"/>
</svg>
`;

const MIRA_SVG = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-hidden="true" focusable="false">
  <ellipse class="ground-shadow" cx="258" cy="468" rx="142" ry="17" fill="#111827" opacity="0.10"/>

  <g class="figure-art">
    <g class="mira-tail">
      <path d="M 294 390 C 350 405 402 440 434 478 C 419 491 395 485 373 468 C 344 446 318 418 286 405 Z" fill="#111827"/>
      <path d="M 386 454 C 407 472 423 483 434 478 C 426 489 409 486 394 473 Z" fill="#F4F5F9" opacity="0.92"/>
      <path d="M 360 432 C 381 448 397 459 409 465 C 400 472 384 466 371 453 Z" fill="#6D28D9" opacity="0.30"/>
    </g>

    <g stroke="#4B5563" stroke-width="9" stroke-linecap="round" fill="none">
      <path d="M 211 431 L 206 457 M 206 457 L 190 466 M 206 457 L 207 470 M 206 457 L 222 466"/>
      <path d="M 301 431 L 306 457 M 306 457 L 290 466 M 306 457 L 307 470 M 306 457 L 322 466"/>
    </g>

    <ellipse cx="256" cy="327" rx="126" ry="132" fill="#111827"/>
    <ellipse cx="256" cy="349" rx="88" ry="99" fill="#F4F5F9"/>

    <path class="wing wing-left" d="M 143 280 C 116 320 122 390 164 423 C 185 439 205 428 204 399 C 203 358 186 306 169 280 Z" fill="#1F2937"/>
    <path class="wing wing-right" d="M 365 277 C 391 310 397 369 369 403 C 351 424 331 414 331 390 C 331 349 346 304 355 281 Z" fill="#1F2937"/>
    <path d="M 159 318 C 149 346 151 374 162 395" stroke="#F4F5F9" stroke-width="9" stroke-linecap="round" opacity="0.9" fill="none"/>
    <path d="M 161 322 C 151 351 154 384 168 405" stroke="#F4F5F9" stroke-width="5" stroke-linecap="round" opacity="0.35" fill="none"/>

    <path d="M 167 252 C 201 270 311 270 345 252 L 337 289 C 302 307 210 307 175 289 Z" fill="#6D28D9"/>
    <path class="scarf-tail" d="M 332 277 C 361 291 373 326 355 344 C 343 356 328 343 333 328 C 338 313 328 300 318 292 Z" fill="#4C1D95"/>

    <g class="mira-head">
      <circle cx="256" cy="184" r="109" fill="#111827"/>
      <path d="M 241 80 C 231 52 209 42 191 46 C 214 51 223 64 225 84 Z" fill="#111827"/>
      <path d="M 257 78 C 260 47 277 34 296 37 C 275 45 269 59 266 80 Z" fill="#111827"/>
      <path d="M 152 196 Q 196 214 248 206 Q 296 214 360 196" fill="none" stroke="#6D28D9" stroke-width="0"/>

      <g class="eyes eyes-normal">
        <circle cx="216" cy="177" r="28" fill="#FFFFFF"/>
        <circle cx="296" cy="177" r="28" fill="#FFFFFF"/>
        <circle class="pupil" cx="222" cy="181" r="13.5" fill="#111827"/>
        <circle class="pupil" cx="302" cy="181" r="13.5" fill="#111827"/>
        <circle class="pupil" cx="227" cy="175" r="5" fill="#FFFFFF"/>
        <circle class="pupil" cx="307" cy="175" r="5" fill="#FFFFFF"/>
      </g>
      <g class="eyes eyes-happy">
        <path d="M 194 184 Q 216 158 238 184" fill="none" stroke="#F4F5F9" stroke-width="12" stroke-linecap="round"/>
        <path d="M 274 184 Q 296 158 318 184" fill="none" stroke="#F4F5F9" stroke-width="12" stroke-linecap="round"/>
      </g>
      <g class="eyes eyes-focus">
        <ellipse cx="216" cy="180" rx="24" ry="16" fill="#FFFFFF"/>
        <ellipse cx="296" cy="180" rx="24" ry="16" fill="#FFFFFF"/>
        <circle cx="221" cy="182" r="11" fill="#111827"/>
        <circle cx="301" cy="182" r="11" fill="#111827"/>
        <circle cx="225" cy="178" r="4" fill="#FFFFFF"/>
        <circle cx="305" cy="178" r="4" fill="#FFFFFF"/>
        <path d="M 186 156 L 240 164" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
        <path d="M 326 156 L 272 164" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
      </g>
      <g class="eyes eyes-worried">
        <circle cx="216" cy="180" r="27" fill="#FFFFFF"/>
        <circle cx="296" cy="180" r="27" fill="#FFFFFF"/>
        <circle cx="222" cy="185" r="12.5" fill="#111827"/>
        <circle cx="302" cy="185" r="12.5" fill="#111827"/>
        <circle cx="227" cy="180" r="4.5" fill="#FFFFFF"/>
        <circle cx="307" cy="180" r="4.5" fill="#FFFFFF"/>
        <path d="M 186 146 L 242 156" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
        <path d="M 326 146 L 270 156" stroke="#F4F5F9" stroke-width="7" stroke-linecap="round"/>
      </g>

      <ellipse class="cheek" cx="186" cy="219" rx="18" ry="9" fill="#A78BFA" opacity="0.32"/>
      <ellipse class="cheek" cx="326" cy="219" rx="18" ry="9" fill="#A78BFA" opacity="0.32"/>

      <g class="beak beak-closed">
        <path d="M 238 205 Q 256 194 274 205 L 263 231 Q 256 241 249 231 Z" fill="#D97706"/>
        <path d="M 247 210 Q 256 206 265 210" stroke="#FBBF24" stroke-width="3" stroke-linecap="round" fill="none"/>
      </g>
      <g class="beak beak-open">
        <path d="M 236 202 Q 256 190 276 202 L 268 214 Q 256 220 244 214 Z" fill="#D97706"/>
        <ellipse cx="256" cy="220" rx="13" ry="12" fill="#7C2D12"/>
        <path d="M 246 232 Q 256 242 266 232 Q 256 227 246 232 Z" fill="#F59E0B"/>
      </g>
    </g>

    <path d="M 331 278 C 353 302 362 345 351 389" stroke="#4C1D95" stroke-width="9" stroke-linecap="round" fill="none"/>
    <g class="mira-page">
      <g transform="translate(338 292) rotate(8)">
        <rect x="0" y="0" width="88" height="108" rx="11" fill="#FFFFFF" stroke="#DDD6FE" stroke-width="3"/>
        <path d="M 14 26 H 74 M 14 43 H 61 M 14 60 H 69" stroke="#9CA3AF" stroke-width="5" stroke-linecap="round"/>
        <path d="M 47 79 L 57 89 L 76 67" stroke="#6D28D9" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
    </g>
  </g>

  <g class="prop prop-think">
    <circle cx="412" cy="128" r="6" fill="#6D28D9"/><circle cx="438" cy="104" r="9" fill="#6D28D9"/><circle cx="470" cy="74" r="12" fill="#6D28D9"/>
  </g>
  <g class="prop prop-work">
    <circle cx="430" cy="104" r="34" fill="#FFFFFF" stroke="#6D28D9" stroke-width="5"/>
    <path d="M416 104 H444 M430 90 V118" stroke="#6D28D9" stroke-width="7" stroke-linecap="round"/>
  </g>
  <g class="prop prop-approval">
    <rect x="392" y="62" width="82" height="82" rx="25" fill="#FEF3C7" stroke="#D97706" stroke-width="6"/>
    <path d="M433 83 V106" stroke="#B45309" stroke-width="9" stroke-linecap="round"/>
    <circle cx="433" cy="122" r="6" fill="#B45309"/>
  </g>
  <g class="prop prop-input">
    <circle cx="434" cy="104" r="40" fill="#E0F2FE" stroke="#0369A1" stroke-width="6"/>
    <path d="M419 93 Q421 77 435 78 Q452 79 450 94 Q448 104 437 108 V113" fill="none" stroke="#075985" stroke-width="8" stroke-linecap="round"/>
    <circle cx="437" cy="126" r="5" fill="#075985"/>
  </g>
  <g class="prop prop-done">
    <circle cx="434" cy="104" r="38" fill="#D1FAE5" stroke="#047857" stroke-width="6"/>
    <path d="M415 104 L429 118 L454 90" fill="none" stroke="#047857" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g class="prop prop-failed">
    <circle cx="434" cy="104" r="38" fill="#FEE2E2" stroke="#B42318" stroke-width="6"/>
    <path d="M434 84 V107" stroke="#B42318" stroke-width="9" stroke-linecap="round"/>
    <circle cx="434" cy="123" r="6" fill="#B42318"/>
  </g>
  <g class="prop prop-cancel">
    <circle cx="434" cy="104" r="38" fill="#E2E8F0" stroke="#475569" stroke-width="6"/>
    <path d="M418 104 H450" stroke="#475569" stroke-width="9" stroke-linecap="round"/>
  </g>
  <g class="mira-sparkles">
    <path class="sparkle sparkle-one" d="M 412 150 l 6 15 15 6 -15 6 -6 15 -6 -15 -15 -6 15 -6 z" fill="#6D28D9" opacity="0.75"/>
    <path class="sparkle sparkle-two" d="M 462 146 l 4 9 9 4 -9 4 -4 9 -4 -9 -9 -4 9 -4 z" fill="#D97706" opacity="0.8"/>
  </g>
</svg>
`;

export const AVATAR_SKINS: Record<SkinInfo["id"], SkinInfo> = {
  orbit: { id: "orbit", name: "Orbit", tagline: "A calm neutral companion." },
  mira: { id: "mira", name: "Mira", tagline: "The openJiuwen Works magpie courier, as a skin." },
};

export const SKIN_IDS: Array<SkinInfo["id"]> = ["orbit", "mira"];

export function getSkinSvg(id: SkinInfo["id"]): string {
  return id === "mira" ? MIRA_SVG : ORBIT_SVG;
}
