// SET - "Mritak": the Azamgarh kit (engine/kits/india) + the story props driven by stage fx.
import React from 'react';
import * as THREE from 'three';
import type {Tod} from '../../engine/look/look';
import {Azamgarh, IndiaProps} from '../../engine/kits/india/azamgarh';
import type {Stage} from './stage';
export const AUDIO: {voice: string | null; bed: string | null} = {voice: 'viraj/voice.wav', bed: null};
export const useSetData = () => null;
type P = {d: null; f: number; st: Stage; cam: THREE.Vector3; vel: (THREE.Vector3 | null)[]; tod: Tod};
export const SetBefore: React.FC<P> = ({f, st, tod}) => (<><Azamgarh tod={tod} /><IndiaProps fx={st.fx} f={f} /></>);
export const SetAfter: React.FC<P> = () => null;
