import React,{useEffect,useRef,useState} from 'react';
import {Mic,Square,X} from 'lucide-react';
import {createLocalDictation,supportsLocalRecognition} from './localDictation.js';
export default function LocalDictation({disabled,onTranscript}){
 const [state,setState]=useState({state:'idle',message:''});
 const controller=useRef(null),append=useRef(onTranscript);
 append.current=onTranscript;
 const Recognition=typeof window!=='undefined'?(window.SpeechRecognition||window.webkitSpeechRecognition):null;
 const supported=supportsLocalRecognition(Recognition);
 useEffect(()=>{const c=createLocalDictation({Recognition,onState:setState,onTranscript:text=>append.current(text)});controller.current=c;return()=>{c.dispose();controller.current=null}},[Recognition]);
 useEffect(()=>{if(disabled)controller.current?.cancel()},[disabled]);
 const active=state.state!=='idle';
 const h=React.createElement;
 const button=(label,Icon,props)=>h('button',{type:'button',className:'tl-secondary',...props},h(Icon,{'aria-hidden':true,size:15}),label);
 return h('div',{className:'tl-local-dictation'},h('div',{className:'tl-dictation-actions'},
  !active?button('Dictate locally',Mic,{disabled:disabled||!supported,onClick:()=>controller.current?.start()}):h(React.Fragment,null,
    button('Stop',Square,{disabled:state.state!=='listening',onClick:()=>controller.current?.stop()}),
    button('Cancel',X,{onClick:()=>controller.current?.cancel()})),
  h('span',{role:'status','aria-live':'polite'},state.message||(!supported?'On-device dictation unavailable; type instead.':'English · on-device only · editable draft'))
 ));
}
